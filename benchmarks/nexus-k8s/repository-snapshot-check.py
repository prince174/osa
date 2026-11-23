"""Real PG/API: empty snapshot, coalesced reads, expiry, error and image grouping."""
import asyncio,json,os
from datetime import datetime
from pathlib import Path
import aiohttp,asyncpg
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import osa

async def main():
    for _ in range(60):
        try:db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    real=osa.repository_snapshot;calls=0;failing=False
    async def snapshot(pool):
        nonlocal calls
        calls+=1
        if failing:raise web.HTTPServiceUnavailable(text='Fixture snapshot unavailable')
        return await real(pool)
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('TRUNCATE scans CASCADE')
        osa.REPOSITORY_SNAPSHOT_TTL=1;osa.repository_snapshot=snapshot
        headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session))) as client:
            async def get():
                async with client.get('/api/repositories',headers=headers) as response:
                    assert response.status==200 and response.headers['Cache-Control']=='no-store'
                    return await response.json()
            async with client.get('/api/repositories') as response:assert response.status==401
            assert calls==0
            empty=await asyncio.gather(*(get() for _ in range(8)))
            assert calls==1 and all(r['images']==[] for r in empty)
            assert len({r['counts_as_of'] for r in empty})==1
            datetime.fromisoformat(empty[0]['counts_as_of'])
            for i in range(2):
                scan=await db.fetchval("INSERT INTO scans(kind,source,subject,version) VALUES('image','docker.io','library/fixture',$1) RETURNING id",'sha256:'+str(i)*64)
                await db.execute("INSERT INTO events(scan_id,repository,reference) VALUES($1,'fixture-gateway','/v2/library/fixture/manifests/latest')",scan)
            cached=await get();assert cached['images']==[] and calls==1
            await asyncio.sleep(1.05)
            results=await asyncio.gather(*(get() for _ in range(8)))
            assert calls==2
            for result in results:
                route=next(r for r in result['routes'] if r['name']=='fixture-gateway')
                assert route['downloads']==2 and route['path']=='/v2/'
                assert result['images']==[{'subject':'library/fixture','downloads':2,'last':route['last']}]
                assert result['counts_as_of']!=cached['counts_as_of']
            before=await db.fetchval('SELECT jsonb_agg(to_jsonb(e) ORDER BY id) FROM events e')
            await asyncio.sleep(1.05);failing=True
            async with client.get('/api/repositories',headers=headers) as response:assert response.status==503
            failing=False
            recovered=await get();assert recovered['images'][0]['downloads']==2
            assert await db.fetchval('SELECT jsonb_agg(to_jsonb(e) ORDER BY id) FROM events e')==before
        print(json.dumps({'pass':True,'empty_snapshot':True,'single_flight_8_requests':True,
                          'expiry_refresh':True,'same_subject_multiple_scans':True,'readonly_and_auth':True,
                          'expired_snapshot_not_silently_served_on_failure':True,'recovery':True}))
    finally:
        osa.repository_snapshot=real
        await db.close()
asyncio.run(main())
