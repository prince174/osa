"""Own PostgreSQL: integrated request, real WAR/OSV, retry and historical replay."""
import asyncio
import hashlib
import io
import json
from pathlib import Path
import sys
import uuid
import zipfile
sys.path[:0]=['/test/prototypes','/app']


async def main():
    import aiohttp
    from aiohttp import web
    import asyncpg
    import osa
    import jvm_request_workflow as workflow
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2,command_timeout=15)
            break
        except (OSError,asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    await db.execute(Path('/app/schema.sql').read_text())
    await db.execute(inventories.SCHEMA);await db.execute(snapshots.SCHEMA)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:
        archive.writestr('META-INF/maven/org.example/fixture/pom.properties','groupId=org.example\nartifactId=fixture\nversion=1.0\n')
    blob=stream.getvalue();digest='sha256:'+hashlib.sha256(blob).hexdigest()
    requests=[]
    async def artifact(request):
        requests.append('artifact');return web.Response(body=blob)
    async def query(request):
        requests.append('feed');return web.json_response({'vulns':[]})
    app=web.Application();app.router.add_get('/fixture.jar',artifact);app.router.add_post('/query',query)
    runner=web.AppRunner(app);await runner.setup()
    site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
    origin='http://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1])
    class Offline:
        def get(self,*args,**kwargs):
            raise aiohttp.ClientConnectionError('Controlled offline')
        def post(self,*args,**kwargs):
            raise aiohttp.ClientConnectionError('Controlled offline')
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            request_id=uuid.uuid4()
            args=(db,session,request_id,origin,'/fixture.jar',digest,origin+'/query')
            async def fail():
                raise RuntimeError('Expected rollback after all stages')
            try:
                await workflow.run(*args,before_commit=fail)
            except RuntimeError:
                pass
            else:
                raise AssertionError('Workflow failure hook ignored')
            assert await db.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==0
            assert await db.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==0
            assert await db.fetchval('SELECT count(*) FROM osv_cache')==0
            requests.clear()
            both=await asyncio.gather(workflow.run(*args),workflow.run(*args))
            assert sorted(r['historical_replay'] for r in both)==[False,True]
            assert requests==['artifact','feed']
            original=both[0]['snapshot']
            before=list(requests)
            try:
                await workflow.run(db,session,request_id,origin,'/fixture.jar','sha256:'+'a'*64,origin+'/query')
            except ValueError:
                pass
            else:
                raise AssertionError('Request identity reused for different artifact')
            assert requests==before
            real_digest='sha256:74c3a02ad451a600844278b46f48a726feb7980b8dbdb6bb64724f0fdb41bf35'
            real_id=uuid.uuid4();public='https://repo.maven.apache.org';path='/maven2/org/apache/wicket/wicket-examples/9.18.0/wicket-examples-9.18.0.war'
            real=await workflow.run(db,session,real_id,public,path,real_digest,osa.OSV)
            report=real['snapshot'];assert report['evaluation']['evaluated_purls']==67 and report['evaluation']['error_purls']==0
            assert report['evaluation']['status']=='partial' and len(report['evaluation']['unknown_archives'])==12
            replay=await workflow.run(db,Offline(),real_id,public,path,real_digest,osa.OSV)
            assert replay['historical_replay'] and replay['snapshot']==report
            fresh=await workflow.run(db,Offline(),uuid.uuid4(),public,path,real_digest,osa.OSV)
            assert not fresh['historical_replay'] and fresh['inventory_reused'] and fresh['snapshot']['evaluation']==report['evaluation']
            await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 second' WHERE endpoint=$1 AND package=(SELECT package FROM osv_cache WHERE endpoint=$1 ORDER BY package LIMIT 1)",osa.OSV)
            outage=await workflow.run(db,Offline(),uuid.uuid4(),public,path,real_digest,osa.OSV)
            assert outage['snapshot']['evaluation']['error_purls']==1 and outage['snapshot']['evaluation']['status']=='partial'
            recovered=await workflow.run(db,session,uuid.uuid4(),public,path,real_digest,osa.OSV)
            assert recovered['inventory_reused'] and recovered['snapshot']['evaluation']['evaluated_purls']==67
            async with db.acquire() as connection:
                assert await snapshots.load(connection,real_id)==report
                assert await snapshots.load(connection,request_id)==original
            assert await db.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==2
            assert await db.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==5
            print(json.dumps({'pass':True,'real_evaluation':report['evaluation'],'all_stage_rollback':True,
                'same_uuid_single_execution':True,'conflicting_uuid_refused_before_http':True,'historical_replay_explicit':True,
                'new_uuid_rechecks_feed_cache':True,'expiry_offline_saved_error':True,'recovery_new_snapshot':True,
                'inventory_rows':2,'snapshot_rows':5,'scope':'Standalone workflow/public WAR/OSV and own PG only; no live events or GUI'}))
    finally:
        await runner.cleanup();await db.close()


asyncio.run(main())
