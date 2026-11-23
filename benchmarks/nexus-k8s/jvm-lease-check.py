"""Own PG/local fixture: WAL bridge, leases, atomic fencing, retries and exhaustion."""
import asyncio
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import uuid
import zipfile
sys.path[:0]=['/test/prototypes','/app']


async def main():
    import aiohttp,asyncpg,durable_spool
    from aiohttp import web
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    import jvm_ingress_link as links
    import jvm_request_workflow as workflow
    import jvm_job_queue as queue
    import jvm_lease_consumer as consumer
    dsn='postgresql://postgres@127.0.0.1/postgres'
    for _ in range(60):
        try:conn=await asyncpg.connect(dsn);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PG unavailable')
    pool=await asyncpg.create_pool(dsn,min_size=1,max_size=2)
    await conn.execute(Path('/app/schema.sql').read_text())
    for schema in (inventories.SCHEMA,snapshots.SCHEMA,links.SCHEMA,queue.SCHEMA):await conn.execute(schema)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:archive.writestr('META-INF/maven/org.example/fixture/pom.properties','groupId=org.example\nartifactId=fixture\nversion=1.0\n')
    blob=stream.getvalue();digest='sha256:'+hashlib.sha256(blob).hexdigest();calls=[]
    async def artifact(request):calls.append('artifact');return web.Response(body=blob)
    async def query(request):calls.append('feed');return web.json_response({'vulns':[]})
    app=web.Application();app.router.add_get('/fixture.jar',artifact);app.router.add_post('/query',query)
    runner=web.AppRunner(app);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
    origin='http://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]);source=origin+'/query'
    def job():return {'version':1,'kind':'jvm','request_id':str(uuid.uuid4()),'origin':origin,'path':'/fixture.jar','digest':digest,'source':source,
        'trusted_ingress':{'origin':'http://trusted-fixture.invalid','path':'/repository/fixture.jar','receipt':{'http_status':200,'registration_status':'204','request_id':uuid.uuid4().hex}}}
    class Offline:
        def get(self,*args,**kwargs):raise AssertionError('Unexpected artifact fetch')
        def post(self,*args,**kwargs):raise AssertionError('Unexpected feed fetch')
    journal=None
    try:
        async with aiohttp.ClientSession() as session:await workflow.run(pool,session,uuid.uuid4(),origin,'/fixture.jar',digest,source)
        assert calls==['artifact','feed'];calls.clear()
        primary=job()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'jobs.sqlite3';journal=durable_spool.Journal('jvm-jobs','test',path=path);journal.put_many([primary])
            assert (await consumer.accept(journal,pool))['state']=='disabled'
            async def lost_ack():raise RuntimeError('Expected lost enqueue ack')
            try:await consumer.accept(journal,pool,enabled=True,after_commit=lost_ack)
            except RuntimeError as error:assert str(error)=='Expected lost enqueue ack'
            else:raise AssertionError('Ack hook ignored')
            assert journal.count()==1 and await conn.fetchval('SELECT count(*) FROM jvm_jobs_proto')==1
            journal.close();journal=durable_spool.Journal('jvm-jobs','test',path=path)
            assert not (await consumer.accept(journal,pool,enabled=True))['inserted'] and journal.count()==0
            journal.close();journal=None
        async def take(name):
            async with pool.acquire() as connection:return await queue.claim(connection,name)
        claims=await asyncio.gather(take('worker-a'),take('worker-b'))
        assert sum(c is not None for c in claims)==1;old=next(c for c in claims if c is not None)
        await conn.execute("UPDATE jvm_jobs_proto SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1",old['id'])
        current=await take('worker-restarted');assert current['attempt']==2 and current['token']!=old['token']
        try:await consumer.execute(pool,Offline(),old)
        except queue.StaleLease:pass
        else:raise AssertionError('Stale worker committed evidence')
        assert await conn.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==1
        assert await conn.fetchval('SELECT count(*) FROM jvm_ingress_links_proto')==0
        result=await consumer.execute(pool,Offline(),current)
        assert result['inventory_reused'] and result['download_registration']
        assert await conn.fetchval('SELECT state FROM jvm_jobs_proto WHERE id=$1',current['id'])=='done'
        assert not await queue.renew(conn,old['id'],old['token']) and not await queue.fail(conn,old['id'],old['token'],'stale')
        retry=job();await queue.enqueue(conn,retry,max_attempts=2);attempt=await take('retry-worker')
        previous=await conn.fetchval('SELECT lease_until FROM jvm_jobs_proto WHERE id=$1',attempt['id'])
        assert await queue.renew(conn,attempt['id'],attempt['token'],lease_seconds=1)
        assert await conn.fetchval('SELECT lease_until FROM jvm_jobs_proto WHERE id=$1',attempt['id'])>=previous
        assert await queue.renew(conn,attempt['id'],attempt['token'])
        assert await conn.fetchval('SELECT lease_until FROM jvm_jobs_proto WHERE id=$1',attempt['id'])>=previous
        assert await queue.fail(conn,attempt['id'],attempt['token'],'controlled_failure',backoff_seconds=60)
        assert await take('too-early') is None
        await conn.execute("UPDATE jvm_jobs_proto SET available_at=clock_timestamp()-interval '1 second' WHERE id=$1",attempt['id'])
        attempt2=await take('retry-worker-2');assert attempt2['attempt']==2
        await queue.fail(conn,attempt2['id'],attempt2['token'],'controlled_final_failure')
        assert await conn.fetchval('SELECT state FROM jvm_jobs_proto WHERE id=$1',attempt2['id'])=='dead'
        crashed=job();await queue.enqueue(conn,crashed,max_attempts=2);first=await take('crashed-worker')
        await conn.execute("UPDATE jvm_jobs_proto SET lease_until=clock_timestamp()-interval '1 second' WHERE id=$1",first['id'])
        last=await take('last-attempt');assert last['attempt']==2
        await conn.execute("UPDATE jvm_jobs_proto SET lease_until=clock_timestamp()+interval '0.05 seconds' WHERE id=$1",last['id'])
        try:
            async with conn.transaction():
                await conn.fetchval('SELECT now()');await conn.execute('SELECT pg_sleep(0.1)')
                await queue.complete(conn,last['id'],last['token'])
        except queue.StaleLease:pass
        else:raise AssertionError('Transaction-stable now() allowed expired completion')
        assert await take('reaper') is None
        assert await conn.fetchval('SELECT state FROM jvm_jobs_proto WHERE id=$1',last['id'])=='dead'
        transitions=[r['state'] for r in await conn.fetch('SELECT state FROM jvm_job_states_proto WHERE job_id=$1 ORDER BY id',current['id'])]
        assert transitions==['stored','processing','processing','done']
        assert await conn.fetchval('SELECT count(*) FROM jvm_jobs_proto')==3
        assert await conn.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==2
        assert await conn.fetchval('SELECT count(*) FROM jvm_ingress_links_proto')==1 and not calls
        print(json.dumps({'pass':True,'wal_enqueue_replay_once':True,'concurrent_claim_once':True,'stale_evidence_rolled_back':True,
            'current_completion_atomic':True,'renewal':True,'retry_delay':True,'exhausted_dead':True,'wall_clock_fencing':True,
            'primary_transitions':transitions,'job_rows':3,'snapshot_rows':2,'link_rows':1,
            'scope':'Own PG/synthetic local fixture; expiry simulated by SQL, no live worker or actual process restart'}))
    finally:
        if journal is not None:journal.close()
        await runner.cleanup();await pool.close();await conn.close()


asyncio.run(main())
