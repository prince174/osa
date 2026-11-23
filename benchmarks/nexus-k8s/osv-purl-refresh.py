"""Real PostgreSQL + deterministic OSV server: refresh, outage, backoff and history."""
import asyncio
import json
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp import web
from aiohttp.test_utils import TestServer
import osa
import operations as ops


async def main():
    db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
    await db.execute(Path('/app/schema.sql').read_text())
    calls=[]
    mode='good'
    async def feed(request):
        queries=(await request.json())['queries'];calls.append(queries)
        if mode=='offline':return web.Response(status=503)
        if mode=='malformed':return web.json_response({'results':[]})
        return web.json_response({'results':[{'vulns':[{'id':'MAL-REFRESH'}]} if q.get('page_token')
                                            else {'next_page_token':'second'} for q in queries]})
    app=web.Application();app.router.add_post('/',feed)
    try:
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            osa.OSV_BATCH=str(server.make_url('/'))
            endpoint=osa.OSV_BATCH
            purl='pkg:pypi/purl-refresh-fixture@1.0.0'
            await ops.cache_advisories(db,(endpoint,'PURL',purl,''),[{'id':'MAL-OLD'}])
            await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute',used_at=now()-interval '1 day' WHERE endpoint=$1",endpoint)
            usage=await db.fetchval('SELECT used_at FROM osv_cache WHERE endpoint=$1',endpoint)
            changed,detail=await osa.refresh_image_purl_cache(db,session)
            assert changed and len(calls)==2
            row=await db.fetchrow('SELECT * FROM osv_cache WHERE endpoint=$1',endpoint)
            assert json.loads(row['advisories'])==[{'id':'MAL-REFRESH'}] and row['used_at']==usage
            assert not (await osa.refresh_image_purl_cache(db,session))[0] and len(calls)==2
            await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE endpoint=$1",endpoint)
            mode='offline'
            async with db.acquire() as conn:
                await ops.run_scheduled_action(conn,'osv-image-purls',300,lambda:osa.refresh_image_purl_cache(db,session))
            state=await db.fetchrow("SELECT state,detail FROM scheduler_status WHERE name='osv-image-purls'")
            assert state['state']=='error'
            row=await db.fetchrow('SELECT *,refresh_after>now() AS retry_delayed,expires_at<now() AS stale FROM osv_cache WHERE endpoint=$1',endpoint)
            assert row['retry_delayed'] and row['stale'] and row['used_at']==usage
            assert json.loads(row['advisories'])==[{'id':'MAL-REFRESH'}]
            assert not (await osa.refresh_image_purl_cache(db,session))[0] and len(calls)==3
            await db.execute('UPDATE osv_cache SET refresh_after=NULL WHERE endpoint=$1',endpoint)
            mode='malformed'
            try:await osa.refresh_image_purl_cache(db,session)
            except RuntimeError:pass
            else:raise AssertionError('Malformed response became successful refresh')
            assert json.loads(await db.fetchval('SELECT advisories FROM osv_cache WHERE endpoint=$1',endpoint))==[{'id':'MAL-REFRESH'}]
            await db.execute('UPDATE osv_cache SET refresh_after=NULL WHERE endpoint=$1',endpoint)
            enabled=await ops.setting(db,'feeds');await ops.save_setting(db,'feeds',{**enabled,'openssf':False})
            before=len(calls);assert not (await osa.refresh_image_purl_cache(db,session))[0] and len(calls)==before
            await ops.save_setting(db,'feeds',enabled)
            await db.execute("UPDATE osv_cache SET used_at=now()-interval '8 days' WHERE endpoint=$1",endpoint)
            assert not (await osa.refresh_image_purl_cache(db,session))[0] and len(calls)==before
            mode='good'
            for number in range(10):
                await ops.cache_advisories(db,(endpoint,'PURL',f'pkg:npm/refresh-limit-{number}@1.0.0',''),[])
            await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE endpoint=$1 AND package LIKE 'pkg:npm/refresh-limit-%'",endpoint)
            first=len(calls)
            assert (await osa.refresh_image_purl_cache(db,session))[0]
            assert len(calls[first])==8
            assert await db.fetchval("SELECT count(*) FROM osv_cache WHERE endpoint=$1 AND package LIKE 'pkg:npm/refresh-limit-%' AND expires_at>now()",endpoint)==8
            assert (await osa.refresh_image_purl_cache(db,session))[0]
            assert await db.fetchval("SELECT count(*) FROM osv_cache WHERE endpoint=$1 AND package LIKE 'pkg:npm/refresh-limit-%' AND expires_at>now()",endpoint)==10
            print(json.dumps({'pass':True,'paginated_refresh':True,'fresh_skipped':True,'usage_age_preserved':True,
                              'outage_scheduler_state':state['state'],'backoff_and_stale_preserved':True,
                              'malformed_rejected':True,'disabled_skipped':True,'inactive_skipped':True,
                              'bounded_batches_verified':[8,2]}))
    finally:await db.close()


asyncio.run(main())
