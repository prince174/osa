"""Actual own worker container SIGKILL/replacement, lease renewal and retry."""
import asyncio
import argparse
import io
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid
import zipfile


async def inside():
    import asyncpg
    sys.path[:0]=['/test/prototypes','/app']
    import operations
    import jvm_archive_inventory as parser
    import jvm_inventory_pipeline as pipeline
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    import jvm_ingress_link as links
    import jvm_job_queue as queue
    import jvm_worker_runtime as runtime
    dsn='postgresql://postgres@127.0.0.1/postgres';mode=sys.argv[1]
    pool=await asyncpg.create_pool(dsn,min_size=1,max_size=2)
    try:
        if mode in ('--init','--enqueue-retry'):
            if mode=='--init':
                await pool.execute(Path('/app/schema.sql').read_text())
                for schema in (inventories.SCHEMA,snapshots.SCHEMA,links.SCHEMA,queue.SCHEMA):await pool.execute(schema)
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w') as archive:archive.writestr('META-INF/maven/org.example/fixture/pom.properties','groupId=org.example\nartifactId=fixture\nversion=1.0\n')
            import hashlib
            blob=stream.getvalue();digest='sha256:'+hashlib.sha256(blob).hexdigest();source='http://offline-fixture.invalid/query'
            async with pool.acquire() as conn:
                if mode=='--init':
                    await inventories.save(conn,digest,pipeline.parser_revision(),parser.inventory(blob,digest))
                    await operations.cache_advisories(conn,(source,'Maven','org.example:fixture','1.0'),[])
                else:digest=await conn.fetchval('SELECT digest FROM jvm_inventory_results_proto LIMIT 1')
                job={'version':1,'kind':'jvm','request_id':str(uuid.uuid4()),'origin':'http://offline-fixture.invalid','path':'/fixture.jar','digest':digest,'source':source,
                    'trusted_ingress':{'origin':'http://trusted-fixture.invalid','path':'/repository/fixture.jar','receipt':{'http_status':200,'registration_status':'204','request_id':uuid.uuid4().hex}}}
                await queue.enqueue(conn,job)
            print(json.dumps({'job_id':job['request_id']}),flush=True);return
        if mode=='--status':
            async with pool.acquire() as conn:
                jobs=await conn.fetch("SELECT id::text,state,attempts,lease_until>clock_timestamp() AS live_lease FROM jvm_jobs_proto ORDER BY created_at")
                snapshots_count=await conn.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')
                links_count=await conn.fetchval('SELECT count(*) FROM jvm_ingress_links_proto')
                states=await conn.fetch('SELECT state FROM jvm_job_states_proto ORDER BY id')
            print(json.dumps({'jobs':[dict(row) for row in jobs],'snapshots':snapshots_count,'links':links_count,'states':[r['state'] for r in states]}),flush=True);return
        class Offline:
            def get(self,*args,**kwargs):raise AssertionError('Unexpected HTTP GET')
            def post(self,*args,**kwargs):raise AssertionError('Unexpected HTTP POST')
        async def hook():
            if mode in ('--hold','--outage-hold'):
                print('PRECOMMIT_READY',flush=True);await asyncio.Event().wait()
            if mode=='--fail':raise RuntimeError('Controlled retry fixture')
        for _ in range(100):
            answer=await runtime.once(pool,Offline(),'process-'+mode,enabled=True,lease_seconds=2,renew_interval=.25,backoff_seconds=1,before_commit=hook)
            if answer['state']!='idle':
                print(json.dumps({k:v for k,v in answer.items() if k!='result'}),flush=True)
                expected=('deferred','lease_lost','retry') if mode=='--outage-hold' else ('done','retry')
                if answer['state'] not in expected:raise RuntimeError(str(answer))
                return
            await asyncio.sleep(.1)
        raise RuntimeError('No job claimed before deadline')
    finally:await pool.close()


def host():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',default='jvm-real-restart-20261121-a')
    args=parser.parse_args()
    import re
    if not re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run):parser.error('Invalid run ID')
    base=Path(__file__).resolve().parent;directory=base/'ingress-runs'/args.run;directory.mkdir(exist_ok=False)
    suffix=uuid.uuid4().hex[:8];pg='osa-jvm-restart-pg-'+suffix;label='jvm-restart-20261121';owned=[]
    def docker(*args,check=True):return subprocess.run(['docker',*args],capture_output=True,text=True,check=check)
    def command(mode):return ['--network','container:'+pg,'--cpus','1','--memory','256m','-v',str(base)+':/test:ro','--entrypoint','python','osa-proxy:ingress-digest-v32','/test/jvm-restart-check.py',mode]
    def client(mode):return json.loads(docker('run','--rm',*command(mode)).stdout)
    def worker(name,mode):
        target='osa-jvm-'+name+'-'+suffix
        docker('run','-d','--name',target,'--label','osa.test='+label,*command(mode));owned.append(target);return target
    def terminal(name):
        for _ in range(150):
            metadata=json.loads(docker('inspect',name).stdout)[0]
            if not metadata['State']['Running']:
                logs=docker('logs',name,check=False);(directory/(name+'.log')).write_text(logs.stdout+logs.stderr)
                assert metadata['State']['ExitCode']==0,logs.stderr
                return json.loads(logs.stdout.strip().splitlines()[-1])
            time.sleep(.1)
        raise RuntimeError('Own worker deadline exceeded')
    try:
        docker('run','-d','--name',pg,'--label','osa.test='+label,'--cpus','2','--memory','384m','-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:17-alpine');owned.append(pg)
        for _ in range(60):
            if docker('exec',pg,'pg_isready','-U','postgres',check=False).returncode==0:break
            time.sleep(.2)
        else:raise RuntimeError('Own PostgreSQL unavailable')
        seed=client('--init');(directory/'seed.json').write_text(json.dumps(seed)+'\n')
        held=worker('held','--hold')
        for _ in range(100):
            if 'PRECOMMIT_READY' in docker('logs',held,check=False).stdout:break
            time.sleep(.1)
        else:raise RuntimeError('Own worker never reached precommit')
        time.sleep(3)  # Exceeds initial two-second lease; renewal must keep it alive.
        active=client('--status');assert active['jobs'][0]['live_lease'] and active['jobs'][0]['attempts']==1
        assert active['snapshots']==active['links']==0
        docker('kill','--signal','KILL',held)
        killed=json.loads(docker('inspect',held).stdout)[0]['State'];assert killed['ExitCode']==137
        rollback=client('--status');assert rollback['snapshots']==rollback['links']==0
        replaced=worker('replacement','--once');recovery=terminal(replaced);assert recovery['state']=='done' and recovery['attempt']==2
        recovered=client('--status');assert recovered['jobs'][0]['state']=='done' and recovered['snapshots']==recovered['links']==1
        client('--enqueue-retry');failing=worker('retry-failure','--fail');failure=terminal(failing);assert failure['state']=='retry'
        waiting=client('--status');assert waiting['jobs'][1]['state']=='stored' and waiting['snapshots']==1
        retry=worker('retry-success','--once');retried=terminal(retry);assert retried['state']=='done' and retried['attempt']==2
        final=client('--status');assert final['snapshots']==final['links']==2 and all(j['state']=='done' for j in final['jobs'])
        proof={'pass':True,'renewal_beyond_initial_lease':True,'actual_worker_sigkill_exit':137,'precommit_rollback':True,
               'replacement_attempt':2,'automatic_failure_retry':True,'final':final,
               'scope':'Actual own Docker worker kill/replacement; own PG/synthetic cached metadata, no whole-PG outage or live workloads'}
        (directory/'result.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps({k:v for k,v in proof.items() if k!='final'}))
    finally:
        for name in reversed(owned):
            metadata=json.loads(docker('inspect',name).stdout)[0];assert metadata['Config']['Labels'].get('osa.test')==label
            docker('stop',name);docker('rm',name)
        (directory/'cleanup.json').write_text(json.dumps({'own_containers':owned,'removed':True})+'\n')


if __name__=='__main__':
    asyncio.run(inside()) if len(sys.argv)>1 and sys.argv[1] in ('--init','--enqueue-retry','--status','--hold','--outage-hold','--fail','--once') else host()
