"""Disposable PostgreSQL: exact snapshots, single-flight, fresh recent rows and expiry."""
import asyncio
import json
import os
from pathlib import Path
import uuid
import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient, TestServer
import osa

class Counted:
    def __init__(self, db): self.db, self.counts = db, 0
    def __getattr__(self, key): return getattr(self.db, key)
    async def fetchrow(self, query, *args):
        if 'AS counts_as_of' in query: self.counts += 1
        return await self.db.fetchrow(query, *args)

async def main():
    for _ in range(60):
        try:
            db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres', min_size=1)
            break
        except (OSError, asyncpg.CannotConnectNowError): await asyncio.sleep(.25)
    else: raise RuntimeError('Disposable database unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('TRUNCATE download_attempts CASCADE')
        async def add(resolved, error):
            await db.execute("INSERT INTO download_attempts(id,date,uri,kind,source,subject,version,repository,resolved,error) VALUES($1,now(),'/test','npm','https://example.org','test','1','fixture',$2,$3)",uuid.uuid4(),resolved,error)
        await add(True,None);await add(False,'Fixture error')
        counted=Counted(db)
        # Real TTL remains 30 seconds; only the disposable app's test TTL is shortened.
        osa.DOWNLOAD_SUMMARY_TTL=1
        async with aiohttp.ClientSession() as session, TestClient(TestServer(osa.admin_app(counted,session))) as client:
            async with client.get('/api/downloads') as response: assert response.status==401
            headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}
            async def get():
                async with client.get('/api/downloads',headers=headers) as response:
                    assert response.status==200
                    return await response.json()
            results=await asyncio.gather(*(get() for _ in range(8)))
            assert counted.counts==1
            assert all((r['total'],r['resolved'],r['errors'])==(2,1,1) for r in results)
            assert len({r['counts_as_of'] for r in results})==1
            await add(True,None)
            cached=await get()
            assert cached['total']==2 and len(cached['recent'])==3
            await asyncio.sleep(1.05)
            fresh=await get()
            assert counted.counts==2 and (fresh['total'],fresh['resolved'],fresh['errors'])==(3,2,1)
            assert fresh['counts_as_of']!=cached['counts_as_of']
            assert await db.fetchval('SELECT count(*) FROM download_attempts')==3
        print(json.dumps({'pass':True,'single_flight_8_requests':True,'exact_snapshot':True,'fresh_recent_rows':True,'expiry_refresh':True,'auth_and_readonly':True}))
    finally: await db.close()
asyncio.run(main())
