"""Real PG query beyond pool default, completion TTL, timeout/backoff and recovery."""
import asyncio,json,logging,os,time
from pathlib import Path
import aiohttp,asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa

async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,command_timeout=15)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    original_sql=osa.REPOSITORY_OBSERVATIONS_SQL;original_snapshot=osa.repository_snapshot;original_ttl=osa.REPOSITORY_SNAPSHOT_TTL
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        os.environ['OSA_ADMIN_TOKEN']='repository-test-'+'x'*40
        headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}
        # Actual PostgreSQL command: exceeds pool command_timeout=15 by one second.
        osa.REPOSITORY_OBSERVATIONS_SQL="""SELECT 'slow-test'::text AS name,'maven'::text AS kind,'https://repo.maven.apache.org/maven2'::text AS source,
          'fixture:artifact'::text AS subject,1::bigint AS downloads,now() AS last,true AS nexus_path,false AS registry_path FROM pg_sleep(16)"""
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,None))) as client:
            started=time.monotonic()
            async with client.get('/api/repositories',headers=headers) as response:
                data=await response.json();assert response.status==200 and any(r['name']=='slow-test' for r in data['routes'])
            query_seconds=time.monotonic()-started;assert query_seconds>=16
            started=time.monotonic()
            async with client.get('/api/repositories',headers=headers) as response:assert response.status==200 and await response.json()==data
            cached_seconds=time.monotonic()-started;assert cached_seconds<2
        osa.REPOSITORY_OBSERVATIONS_SQL=original_sql
        # Deliberately slower than TTL: immediate repeat must still use completed cache.
        calls=0
        async def slow(pool):
            nonlocal calls
            calls+=1;await asyncio.sleep(.4);return {'routes':[],'images':[],'counts_as_of':'fixture','cache_ttl_seconds':.15}
        osa.repository_snapshot=slow;osa.REPOSITORY_SNAPSHOT_TTL=.15
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,None))) as client:
            for _ in range(2):
                async with client.get('/api/repositories',headers=headers) as response:assert response.status==200
            assert calls==1
        records=[]
        class Capture(logging.Handler):
            def emit(self,record):records.append(record)
        capture=Capture();osa.LOG.addHandler(capture)
        calls=0
        async def failure(pool):
            nonlocal calls
            calls+=1;raise TimeoutError('Synthetic repository read timeout')
        osa.repository_snapshot=failure
        try:
            async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,None))) as client:
                for _ in range(2):
                    async with client.get('/api/repositories',headers=headers) as response:
                        assert response.status==503 and response.headers['Retry-After']=='5' and response.headers['Cache-Control']=='no-store'
                        assert 'срез' in await response.text()
                assert calls==1 and len(records)==1 and records[0].exc_info and records[0].exc_info[0] is TimeoutError
                osa.repository_snapshot=original_snapshot;osa.REPOSITORY_SNAPSHOT_TTL=original_ttl
                await asyncio.sleep(5.05)
                async with client.get('/api/repositories',headers=headers) as response:assert response.status==200
        finally:osa.LOG.removeHandler(capture)
        print(json.dumps({'pass':True,'pool_default_seconds':15,'repository_timeout_seconds':osa.REPOSITORY_QUERY_TIMEOUT,
            'real_query_seconds':round(query_seconds,3),'cached_seconds':round(cached_seconds,3),'ttl_starts_after_completion':True,
            'timeout_503_retry_after':True,'retry_backoff_no_repeated_query':True,'exception_trace_retained':True,'recovery':True}))
    finally:
        osa.REPOSITORY_OBSERVATIONS_SQL=original_sql;osa.repository_snapshot=original_snapshot;osa.REPOSITORY_SNAPSHOT_TTL=original_ttl
        await db.close()

asyncio.run(main())
