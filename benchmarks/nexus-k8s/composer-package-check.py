"""Approved Composer coordinates, migration, WAL replay, OSV outages and report on disposable PG."""
import asyncio,json,os,tempfile,uuid
from pathlib import Path
import aiohttp,asyncpg
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import osa,operations as ops,ingress,durable_spool

async def main():
    for _ in range(60):
        try:db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute("UPDATE settings SET value=value || '{\"osv_composer\":false}'::jsonb WHERE key='feeds'")
        await db.execute(Path('/app/schema.sql').read_text())
        assert not (await ops.setting(db,'feeds'))['osv_composer']
        await db.execute("UPDATE settings SET value=value || '{\"osv_composer\":true}'::jsonb WHERE key='feeds'")
        path='symfony/process/legacy.zip/'+'a'*40
        binding={'path':path,'package':'symfony/process','version':'4.4.0'}
        osa.COMPOSER_BINDINGS=osa.parse_composer_bindings(json.dumps([binding]))
        assert osa.composer_subject(path)==('symfony/process','4.4.0')
        negative=['config.json','packages.json',path+'x',path.replace('a'*40,'b'*40),'symfony/process/legacy.zip/../tag']
        for relative in negative:assert osa.composer_subject(relative) is None
        for invalid in [{},[binding,binding],[{**binding,'path':'../process/legacy.zip/'+'a'*40}],
                        [{**binding,'version':'dev-main'}],[{**binding,'package':'SymFony/process'}],
                        [{**binding,'extra':'untrusted'}],[{**binding,'version':'v4.4.0'}]]:
            try:osa.parse_composer_bindings(json.dumps(invalid))
            except ValueError:pass
            else:raise AssertionError('Invalid/ambiguous binding accepted')
        offline=False;calls=[]
        async def feed(request):
            body=await request.json();calls.append(body)
            if offline:raise web.HTTPServiceUnavailable()
            assert body['package']=={'ecosystem':'Packagist','name':'symfony/process'} and body['version']=='4.4.0'
            return web.json_response({'vulns':[{'id':'COMPOSER-FIXTURE','summary':'Fixture','database_specific':{'severity':'HIGH'}},
                                               {'id':'MAL-COMPOSER-FIXTURE','summary':'Synthetic fixture only'}]})
        app=web.Application();app.router.add_post('/',feed)
        os.environ['OSA_ADMIN_TOKEN']='cargo-admin-'+'x'*40;os.environ['OSA_INGRESS_TOKEN']='cargo-ingress-'+'y'*40
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            async with TestServer(app) as server,aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                osa.COMPOSER_OSV=str(server.make_url('/'));key=uuid.uuid4()
                headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET','X-OSA-Kind':'composer',
                    'X-OSA-Source':'https://codeload.github.com','X-OSA-Repository':'fixture-composer','X-OSA-Request-ID':key.hex,
                    'X-OSA-URI':'/repository/fixture-composer/'+path}
                async with client.post('/api/downloads',headers={**headers,'X-OSA-Source':'https://untrusted.invalid'}) as response:assert response.status==400
                skipped=[]
                for relative,method in [(p,'GET') for p in negative]+[(path,'HEAD')]:
                    ignored=uuid.uuid4();skipped.append(ignored)
                    async with client.post('/api/downloads',headers={**headers,'X-OSA-Request-ID':ignored.hex,'X-OSA-Method':method,
                        'X-OSA-URI':'/repository/fixture-composer/'+relative}) as response:assert response.status==204
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy));assert await durable_spool.flush(journal,10)
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',key)==1
                unknown=await db.fetch('SELECT * FROM download_attempts WHERE id=ANY($1::uuid[])',skipped)
                assert len(unknown)==1 and unknown[0]['error']==ingress.COMPOSER_UNMAPPED
                assert not unknown[0]['resolved'] and unknown[0]['subject']==unknown[0]['version']==''
                assert not await db.fetchval('SELECT count(*) FROM download_components WHERE attempt_id=$1',unknown[0]['id'])
                row=await ops.claim(db,'composer','fixture',osa.evaluate_saved_policy);assert row
                findings,inventory=await osa.analyze(db,session,row,'/tmp/unused')
                assert {f['type'] for f in findings}=={'vulnerability','malware'} and inventory[0]['purl']=='pkg:composer/symfony/process@4.4.0'
                await ops.complete_event(db,row,findings,inventory,None,osa.evaluate_saved_policy)
                offline=True
                assert await osa.analyze(db,session,row,'/tmp/unused')==(findings,inventory) and len(calls)==1
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem='Packagist'")
                try:await osa.analyze(db,session,row,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Unavailable feed silently accepted')
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    report=await response.json();assert response.status==200 and len(report['findings'])==2 and report['kind']=='composer'
            journal.close()
        print(json.dumps({'pass':True,'approved_composer_coordinates':True,'migration_preserves_disabled_feed':True,'metadata_head_invalid_paths_ignored':True,'unknown_valid_dist_audited_without_scan':True,
            'durable_uuid_replay':True,'osv_vulnerability_malware_fixture':True,'fresh_offline_cache':True,'stale_outage_rejected':True,'report_api':True}))
    finally:await db.close()
asyncio.run(main())
