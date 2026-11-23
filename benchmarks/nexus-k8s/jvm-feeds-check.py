"""Own PostgreSQL: live known WAR PURLs, cache outage/expiry, synthetic MAL controls."""
import asyncio
import copy
import json
from pathlib import Path
import sys
sys.path.insert(0,'/test/prototypes')
sys.path.insert(0,'/app')


async def main():
    import aiohttp
    from aiohttp import web
    import asyncpg
    import osa
    import jvm_inventory_feeds as feeds
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=5,command_timeout=15)
            break
        except (OSError,asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    await db.execute(Path('/app/schema.sql').read_text())
    fixture=json.loads(Path('/test/ingress-runs/jvm-process-20261121-a/result.json').read_text())
    inventory=fixture['real_inventory']
    class Offline:
        def post(self,*args,**kwargs):
            raise aiohttp.ClientConnectionError('Controlled offline fixture')
    # Synthetic advisories never enter the live service DB or public feed.
    requests=[]
    async def query(request):
        requests.append(await request.json())
        return web.json_response({'vulns':[{'id':'GHSA-fixture-0000-0000','summary':'Synthetic vulnerable component'},
                                          {'id':'MAL-0000-0000','summary':'Synthetic known malware'}]})
    app=web.Application();app.router.add_post('/query',query)
    runner=web.AppRunner(app);await runner.setup()
    site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
    endpoint='http://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1])+'/query'
    small=copy.deepcopy(inventory);small['components']=small['components'][:1];small['archives_without_coordinates']=[]
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            both=await feeds.evaluate(db,session,small,endpoint)
            assert both['finding_count']==2 and len(requests)==1
            malware=await feeds.evaluate(db,Offline(),small,endpoint,vulnerabilities=False)
            assert malware['finding_count']==1 and malware['packages'][0]['findings'][0]['type']=='malware'
            vulnerabilities=await feeds.evaluate(db,Offline(),small,endpoint,openssf=False)
            assert vulnerabilities['finding_count']==1 and vulnerabilities['packages'][0]['findings'][0]['type']=='vulnerability'
            disabled=await feeds.evaluate(db,Offline(),small,endpoint,openssf=False,vulnerabilities=False)
            assert disabled['status']=='partial' and disabled['packages'][0]['state']=='disabled'
            await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 second' WHERE endpoint=$1",endpoint)
            stale=await feeds.evaluate(db,Offline(),small,endpoint)
            assert stale['status']=='partial' and stale['error_purls']==1
            assert await db.fetchval('SELECT jsonb_array_length(advisories) FROM osv_cache WHERE endpoint=$1',endpoint)==2
            # Actual OSV queries for every confirmed coordinate; no queries guessed from filenames.
            real=await feeds.evaluate(db,session,inventory,osa.OSV)
            assert real['evaluated_purls']==67 and real['error_purls']==0,real
            assert real['status']=='partial' and len(real['unknown_archives'])==12
            offline=await feeds.evaluate(db,Offline(),inventory,osa.OSV)
            assert offline==real
            counts=await db.fetchrow("SELECT count(*) AS rows,count(*) FILTER(WHERE expires_at>now()) AS fresh FROM osv_cache WHERE endpoint=$1",osa.OSV)
            assert counts['rows']==counts['fresh']==67
            component=inventory['components'][0]
            await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 second' WHERE endpoint=$1 AND package=$2 AND version=$3",osa.OSV,component['group']+':'+component['artifact'],component['version'])
            outage=await feeds.evaluate(db,Offline(),inventory,osa.OSV)
            assert outage['evaluated_purls']==66 and outage['error_purls']==1 and outage['status']=='partial'
            recovered=await feeds.evaluate(db,session,inventory,osa.OSV)
            assert recovered['evaluated_purls']==67 and recovered['error_purls']==0
            print(json.dumps({'pass':True,'real_evaluation':real,'cache_rows':dict(counts),
                'fresh_cache_offline_same_result':True,'stale_cache_offline_explicit_error':True,'recovery':True,
                'synthetic_controls':{'both':both,'malware_only':malware,'vulnerabilities_only':vulnerabilities,'disabled':disabled},
                'scope':'Disposable PostgreSQL and external OSV; no live service events/GUI. Synthetic MAL is test-only.'}))
    finally:
        await runner.cleanup();await db.close()


asyncio.run(main())
