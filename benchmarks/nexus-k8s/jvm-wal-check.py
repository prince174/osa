"""Own PG: kill worker backend before commit, reopen FULL WAL, replay lost ack."""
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
    import jvm_job_consumer as consumer
    dsn='postgresql://postgres@127.0.0.1/postgres'
    for _ in range(60):
        try:control=await asyncpg.connect(dsn);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PostgreSQL unavailable')
    pool=await asyncpg.create_pool(dsn,min_size=1,max_size=1)
    await control.execute(Path('/app/schema.sql').read_text());await control.execute(inventories.SCHEMA)
    await control.execute(snapshots.SCHEMA);await control.execute(links.SCHEMA)
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as archive:
        archive.writestr('META-INF/maven/org.example/fixture/pom.properties','groupId=org.example\nartifactId=fixture\nversion=1.0\n')
    blob=buffer.getvalue();digest='sha256:'+hashlib.sha256(blob).hexdigest();requests=[]
    async def artifact(request):requests.append('artifact');return web.Response(body=blob)
    async def query(request):requests.append('feed');return web.json_response({'vulns':[]})
    app=web.Application();app.router.add_get('/fixture.jar',artifact);app.router.add_post('/query',query)
    runner=web.AppRunner(app);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
    origin='http://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]);source=origin+'/query'
    class Offline:
        def get(self,*args,**kwargs):raise AssertionError('Unexpected artifact fetch on digest cache hit')
        def post(self,*args,**kwargs):raise AssertionError('Unexpected feed fetch on fresh cache hit')
    journal=None
    try:
        async with aiohttp.ClientSession() as session:
            await workflow.run(pool,session,uuid.uuid4(),origin,'/fixture.jar',digest,source)
        assert requests==['artifact','feed'];requests.clear()
        jobs=[]
        for _ in range(2):
            jobs.append({'version':1,'kind':'jvm','request_id':str(uuid.uuid4()),'origin':origin,'path':'/fixture.jar','digest':digest,'source':source,
                'trusted_ingress':{'origin':'http://trusted-fixture.invalid','path':'/repository/fixture.jar',
                    'receipt':{'http_status':200,'registration_status':'204','request_id':uuid.uuid4().hex}}})
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'jobs.sqlite3';journal=durable_spool.Journal('jvm-jobs','test',path=path)
            assert journal.conn.execute('PRAGMA synchronous').fetchone()[0]==2
            journal.put_many(jobs);journal.close();journal=durable_spool.Journal('jvm-jobs','test',path=path)
            assert journal.count()==2 and (await consumer.one(journal,pool,Offline()))['state']=='disabled'
            async def disconnect():
                pids=await control.fetch("SELECT pid FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND state='idle in transaction'")
                assert len(pids)==1
                assert await control.fetchval('SELECT pg_terminate_backend($1)',pids[0]['pid'])
            failed=False
            try:await consumer.one(journal,pool,Offline(),enabled=True,before_commit=disconnect)
            except (asyncpg.PostgresConnectionError,asyncpg.InterfaceError):failed=True
            assert failed and journal.count()==2
            assert await control.fetchval('SELECT count(*) FROM jvm_ingress_links_proto')==0
            assert await control.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==1  # warmup only
            journal.close();journal=durable_spool.Journal('jvm-jobs','test',path=path)
            async def lost_ack():raise RuntimeError('Expected crash window after commit before WAL ack')
            try:await consumer.one(journal,pool,Offline(),enabled=True,after_commit=lost_ack)
            except RuntimeError as error:assert 'Expected crash window' in str(error)
            else:raise AssertionError('Lost ack hook not called')
            assert journal.count()==2
            journal.close();journal=durable_spool.Journal('jvm-jobs','test',path=path)
            replay=await consumer.one(journal,pool,Offline(),enabled=True)
            assert replay['result']['historical_replay'] and journal.count()==1
            second=await consumer.one(journal,pool,Offline(),enabled=True)
            assert second['result']['inventory_reused'] and journal.count()==0
            assert second['result']['download_registration']['ingress_id']==str(uuid.UUID(jobs[1]['trusted_ingress']['receipt']['request_id']))
            async with pool.acquire() as connection:
                original=await snapshots.load(connection,jobs[0]['request_id'])
            conflict={**jobs[0]['trusted_ingress'],'receipt':{**jobs[0]['trusted_ingress']['receipt'],'request_id':str(uuid.uuid4())}}
            try:await workflow.run(pool,Offline(),jobs[0]['request_id'],origin,'/fixture.jar',digest,source,link_ingress=True,trusted_ingress=conflict)
            except ValueError:pass
            else:raise AssertionError('Historical receipt overwritten')
            assert await control.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==1
            assert await control.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==3
            assert await control.fetchval('SELECT count(*) FROM jvm_ingress_links_proto')==2
            assert not requests
            journal.close();journal=None
        print(json.dumps({'pass':True,'full_wal_reopened':True,'disabled_gate_preserves_jobs':True,'pg_backend_loss_before_commit_recovered':True,
            'lost_commit_ack_replay_without_duplicates':True,'cache_hits_link_trusted_receipts_without_http':True,
            'conflicting_historical_receipt_refused':True,'inventory_rows':1,'snapshot_rows':3,'link_rows':2,'wal_pending':0,
            'scope':'Own PG + local HTTP/synthetic ingress envelopes; no live queue, Nexus or real receipts'}))
    finally:
        if journal is not None:journal.close()
        await runner.cleanup();await pool.close();await control.close()


asyncio.run(main())
