"""Admin cache counters: real disposable PostgreSQL, no upstream requests."""
import asyncio
import json
import os
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient, TestServer
import osa


async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable database unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        osa.OSV='https://fixture.invalid/query?token=never-expose-fixture'
        osa.NPM_OSV=osa.OSV;osa.OSV_BATCH=osa.OSV+'batch'
        os.environ['OSA_ADMIN_TOKEN']='admin-fixture-'+'x'*40
        os.environ['OSA_INGRESS_TOKEN']='ingress-fixture-'+'y'*40
        async def seed(ecosystem,name,expiry,usage,retry,endpoint=None):
            await db.execute("""INSERT INTO osv_cache(endpoint,ecosystem,package,version,advisories,expires_at,used_at,refresh_after)
                VALUES($1,$2,$3,'1','[]',now()+make_interval(secs=>$4),now()+make_interval(secs=>$5),
                CASE WHEN $6::int IS NULL THEN NULL ELSE now()+make_interval(secs=>$6) END)""",
                endpoint or osa.OSV,ecosystem,name,expiry,usage,retry)
        await seed('npm','fresh',3600,0,None)
        await seed('npm','eligible',-3600,0,None)
        await seed('npm','backoff',-3600,0,1800)
        await seed('npm','inactive',-3600,-8*86400,None)
        await seed('npm','old-endpoint',3600,0,None,'https://unused.invalid')
        before=await db.fetchval('SELECT count(*) FROM osv_cache')
        async with aiohttp.ClientSession() as session, TestClient(TestServer(osa.admin_app(db,session))) as client:
            for token in [None,os.environ['OSA_INGRESS_TOKEN']]:
                async with client.get('/api/feeds/cache',headers={} if token is None else {'Authorization':'Bearer '+token}) as response:
                    assert response.status==401
            async with client.get('/api/feeds/cache',headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                assert response.status==200 and response.headers['Cache-Control']=='no-store'
                rows=await response.json()
            assert len(rows)==1
            row=rows[0]
            assert {key:row[key] for key in ['ecosystem','total','fresh','expired','backoff','eligible']}=={
                'ecosystem':'npm','total':4,'fresh':1,'expired':3,'backoff':1,'eligible':1}
            assert row['oldest_expired_at'] and row['retry_at']
            assert 'never-expose' not in json.dumps(rows) and 'endpoint' not in row
            assert await db.fetchval('SELECT count(*) FROM osv_cache')==before
            print(json.dumps({'pass':True,'counters':row,'admin_only':True,'no_store':True,
                              'old_endpoint_excluded':True,'endpoint_not_exposed':True,'read_only':True}))
    finally:await db.close()


asyncio.run(main())
