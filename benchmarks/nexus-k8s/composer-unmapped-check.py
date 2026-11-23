"""No-DB durable intake, unmapped Composer audit, replay, API and bounded retention."""
import asyncio,json,os,tempfile,uuid
from pathlib import Path
import aiohttp,asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa,ingress,durable_spool,image_store

async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        os.environ['OSA_ADMIN_TOKEN']='fixture-admin-'+'x'*40
        os.environ['OSA_INGRESS_TOKEN']='fixture-ingress-'+'y'*40
        osa.COMPOSER_BINDINGS={}
        key=uuid.uuid4()
        path='/repository/fixture-composer/symfony/process/legacy.zip/'+'b'*40
        headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET',
            'X-OSA-Kind':'composer','X-OSA-Source':'https://codeload.github.com',
            'X-OSA-Repository':'fixture-composer','X-OSA-Request-ID':key.hex,
            'X-OSA-URI':path+'?token=must-not-persist'}
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            # None deliberately proves intake does not access PostgreSQL.
            async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(None,session,journal))) as client:
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                async with client.post('/api/downloads',headers={**headers,'X-OSA-Request-ID':'bad'}) as response:assert response.status==400
                original=journal.put_many
                def unavailable(_):raise durable_spool.SpoolUnavailable('Fixture disk failure')
                journal.put_many=unavailable
                try:
                    async with client.post('/api/downloads',headers={**headers,'X-OSA-Request-ID':uuid.uuid4().hex}) as response:assert response.status==503
                finally:journal.put_many=original
            task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy))
            assert await durable_spool.flush(journal,10)
            task.cancel();await asyncio.gather(task,return_exceptions=True)
            row=await db.fetchrow('SELECT * FROM download_attempts WHERE id=$1',key)
            assert row and row['uri']==path and row['error']==ingress.COMPOSER_UNMAPPED
            assert not row['resolved'] and row['subject']==row['version']==''
            assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',key)==1
            assert await db.fetchval('SELECT count(*) FROM download_components WHERE attempt_id=$1',key)==0
            assert await db.fetchval('SELECT count(*) FROM events WHERE observation_id=$1',key)==0
            async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                async with client.get('/api/unmapped-downloads') as response:assert response.status==401
                async with client.get('/api/unmapped-downloads',headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    body=await response.json()
                    assert response.status==200 and response.headers['Cache-Control']=='no-store'
                    item=next(x for x in body['items'] if x['id']==str(key))
                    assert item['uri']==path and 'scan_id' not in item and body['limit']==100
            await db.execute("UPDATE download_attempts SET date=now()-interval '91 days' WHERE id=$1",key)
            pending=uuid.uuid4()
            await db.execute("""INSERT INTO download_attempts(id,date,uri,kind,source,subject,version,repository)
                VALUES($1,now()-interval '91 days','/v2/test/manifests/latest','image','docker.io','test','latest','fixture')""",pending)
            changed,detail=await image_store.cleanup(db,manual=True)
            assert changed and json.loads(detail)['download_attempts']>=1
            assert not await db.fetchval('SELECT true FROM download_attempts WHERE id=$1',key)
            assert await db.fetchval('SELECT true FROM download_attempts WHERE id=$1',pending)
            journal.close()
        print(json.dumps({'pass':True,'no_db_intake':True,'uuid_replay':True,'no_fabricated_scan':True,
            'query_secret_removed':True,'authenticated_api':True,'spool_failure_rejected':True,'retention_preserves_pending_oci':True}))
    finally:await db.close()

asyncio.run(main())
