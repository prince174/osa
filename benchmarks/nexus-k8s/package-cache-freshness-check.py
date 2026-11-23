"""Real PG + HTTP feed: each active package attempt must consult current OSV cache."""
import asyncio,json,os
from pathlib import Path
import aiohttp,asyncpg
from aiohttp import web
from aiohttp.test_utils import TestServer
import osa,operations as ops

async def main():
    for _ in range(60):
        try:db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    await db.execute(Path('/app/schema.sql').read_text())
    await db.execute('TRUNCATE scans,download_attempts,osv_cache CASCADE')
    generation=0;offline=False;calls=0
    async def feed(request):
        nonlocal calls
        calls+=1;await request.json()
        if offline:raise web.HTTPServiceUnavailable()
        return web.json_response({'vulns':[] if generation==0 else [{'id':'CACHE-FRESHNESS-FIXTURE','summary':'Synthetic fixture','database_specific':{'severity':'HIGH'}}]})
    app=web.Application();app.router.add_post('/',feed);proof=[]
    try:
        async with TestServer(app) as server,aiohttp.ClientSession() as session:
            endpoint=str(server.make_url('/'))
            for attr in ('OSV','NPM_OSV','PYPI_OSV','GO_OSV','GEM_OSV','NUGET_OSV','CARGO_OSV'):setattr(osa,attr,endpoint)
            cases=[('maven','Maven','osv_vuln','org.test:fixture'),('npm','npm','osv_npm','fixture'),
                ('pypi','PyPI','osv_pypi','fixture'),('go','Go','osv_go','example.org/fixture'),
                ('gem','RubyGems','osv_gem','fixture'),('nuget','NuGet','osv_nuget','fixture'),('cargo','crates.io','osv_cargo','fixture')]
            for kind,ecosystem,flag,subject in cases:
                generation=0;offline=False;before=calls
                event=(kind,'https://fixture.invalid',subject,'1.0.0','cache-fixture','fixture')
                async def claim():
                    await ops.store_events(db,[event]);row=await ops.claim(db,kind,'cache-fixture',osa.evaluate_saved_policy)
                    assert row is not None,'Active '+kind+' reused a saved scan without checking OSV cache'
                    return row
                async def complete(row):
                    result=await osa.analyze(db,session,row,'/tmp/unused')
                    await ops.complete_event(db,row,*result,None,osa.evaluate_saved_policy);return result
                first=await claim();assert not (await complete(first))[0]
                second=await claim();assert not (await complete(second))[0] and calls==before+1,'Fresh cache should avoid network'
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem=$1",ecosystem)
                generation=1
                changed,_=await ops.refresh_osv_cache(db,session,endpoint,ecosystem,flag);assert changed
                third=await claim();assert len((await complete(third))[0])==1 and calls==before+2,'New background feed result not applied'
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem=$1",ecosystem)
                offline=True;fourth=await claim()
                try:await osa.analyze(db,session,fourth,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Expired cache and offline feed silently reused clean result')
                await ops.complete_event(db,fourth,[],[], 'Fixture feed unavailable',osa.evaluate_saved_policy)
                for _ in range(2):
                    await db.execute("UPDATE events SET lease_until=now()-interval '1 second' WHERE id=$1",fourth['event_id'])
                    retry=await ops.claim(db,kind,'cache-fixture',osa.evaluate_saved_policy)
                    assert retry and retry['event_id']==fourth['event_id']
                    try:await osa.analyze(db,session,retry,'/tmp/unused')
                    except aiohttp.ClientResponseError as exc:assert exc.status==503
                    else:raise AssertionError('Retry silently accepted expired cache')
                    await ops.complete_event(db,retry,[],[],'Fixture feed unavailable',osa.evaluate_saved_policy)
                # Existing one-minute error backoff remains; it never reports success.
                await ops.store_events(db,[event]);assert await ops.claim(db,kind,'cache-fixture',osa.evaluate_saved_policy) is None
                row=await db.fetchrow('SELECT success,reused FROM events WHERE scan_id=$1 ORDER BY id DESC LIMIT 1',first['scan_id'])
                assert not row['success'] and row['reused']
                proof.append({'kind':kind,'fresh_cache_no_network':True,'background_update_applied':True,'expired_outage_not_clean':True,'error_backoff_preserved':True})
            # A fully disabled ecosystem can retain the previous local empty result.
            flags=await ops.setting(db,'feeds');flags.update(osv_cargo=False,openssf=False)
            await ops.save_setting(db,'feeds',flags)
            event=('cargo','https://disabled.invalid','disabled','1.0.0','cache-fixture','fixture')
            await ops.store_events(db,[event]);row=await ops.claim(db,'cargo','cache-fixture',osa.evaluate_saved_policy);assert row
            await ops.complete_event(db,row,[],osa.package_inventory(row),None,osa.evaluate_saved_policy)
            await ops.store_events(db,[event]);assert await ops.claim(db,'cargo','cache-fixture',osa.evaluate_saved_policy) is None
            assert await db.fetchval('SELECT reused AND success FROM events WHERE scan_id=$1 ORDER BY id DESC LIMIT 1',row['scan_id'])
        print(json.dumps({'pass':True,'ecosystems':proof,'disabled_sources_reuse_preserved':True,'fixture_only':True}))
    finally:await db.close()
asyncio.run(main())
