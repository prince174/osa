"""Keyset pagination on real disposable PostgreSQL; no fixtures in the shared stand."""
import asyncio,json,os,uuid
from datetime import datetime,timezone
from pathlib import Path
import aiohttp,asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa,ingress

async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        # This connection is hardcoded to a disposable DB in a dedicated network namespace.
        await db.execute('TRUNCATE download_attempts CASCADE')
        stamp=datetime.now(timezone.utc)
        ids=[uuid.UUID(int=i+1) for i in range(205)]
        await db.executemany("""INSERT INTO download_attempts(id,date,uri,kind,source,subject,version,repository,error)
            VALUES($1::uuid,$2,'/fixture/'||$1::uuid::text,'composer','https://codeload.github.com','','','fixture',$3)""",
            [(key,stamp,ingress.COMPOSER_UNMAPPED) for key in ids])
        os.environ['OSA_ADMIN_TOKEN']='pagination-fixture-'+'x'*40
        headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,None))) as client:
            seen=[];cursor=None;sizes=[]
            while True:
                async with client.get('/api/unmapped-downloads',params={'before':cursor} if cursor else {},headers=headers) as response:
                    page=await response.json();assert response.status==200 and response.headers['Cache-Control']=='no-store'
                seen.extend(x['id'] for x in page['items']);sizes.append(len(page['items']))
                if cursor is None:
                    # Cursor is self-contained: deletion of the boundary must not invalidate it.
                    await db.execute('DELETE FROM download_attempts WHERE id=$1',uuid.UUID(page['items'][-1]['id']))
                    # Newer intake cannot shift an OFFSET and cause repeated records.
                    await db.execute("""INSERT INTO download_attempts(id,date,uri,kind,source,subject,version,repository,error)
                        VALUES($1,clock_timestamp(),'/new','composer','https://codeload.github.com','','','fixture',$2)""",uuid.uuid4(),ingress.COMPOSER_UNMAPPED)
                cursor=page['next_cursor']
                assert page['has_more']==bool(cursor)
                if not cursor:break
            assert sizes==[100,100,5] and seen==[str(key) for key in ids] and len(set(seen))==205
            for bad in ('','null','{}','[1,2]','["2026-01-01","bad"]','["2026-01-01T00:00:00","'+str(ids[0])+'"]','x'*201):
                async with client.get('/api/unmapped-downloads',params={'before':bad},headers=headers) as response:assert response.status==400
        print(json.dumps({'pass':True,'rows':205,'page_sizes':sizes,'timestamp_ties':True,'no_duplicates_or_missing':True,
            'concurrent_insert_stable':True,'deleted_boundary_supported':True,'invalid_cursors_rejected':True}))
    finally:await db.close()

asyncio.run(main())
