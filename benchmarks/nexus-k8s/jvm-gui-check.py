"""Disposable loopback-only prototype viewer; reuses existing browser CDP without restart."""
import asyncio
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


async def serve():
    import asyncpg
    from aiohttp import web
    sys.path[:0]=['/test/prototypes','/app']
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    import jvm_report_api
    import jvm_request_workflow as workflow
    import jvm_ingress_link as ingress_links
    pool=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2)
    try:
        if '--nexus' in sys.argv:
            import aiohttp
            import osa
            await pool.execute(Path('/app/schema.sql').read_text())
        await pool.execute(inventories.SCHEMA);await pool.execute(snapshots.SCHEMA)
        if '--nexus' in sys.argv:await pool.execute(ingress_links.SCHEMA)
        fixture=json.loads(Path('/test/ingress-runs/jvm-process-20261121-a/result.json').read_text())
        evaluation=json.loads(Path('/test/ingress-runs/jvm-feeds-20261121-b/result.json').read_text())['real_evaluation']
        digest=fixture['real_war_digest'];revision='viewer-fixture-v1'
        if '--nexus' in sys.argv:
            origin=os.environ['OSA_PROTO_NEXUS_ORIGIN']
            path='/repository/osa-cross-maven/org/apache/wicket/wicket-examples/9.18.0/wicket-examples-9.18.0.war'
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45)) as session:
                result=await workflow.run(pool,session,'6f06012c-1ad9-4c7b-b5b6-27f25a055ce1',origin,path,digest,osa.OSV,link_ingress=True)
            assert not result['historical_replay'] and not result['inventory_reused']
            receipt=result['download_receipt'];assert receipt['http_status']==200 and receipt['registration_status']=='204'
            uuid.UUID(receipt['request_id'])
            assert result['download_registration']['ingress_id']==str(uuid.UUID(receipt['request_id']))
            evaluation=result['snapshot']['evaluation'];revision=result['snapshot']['parser_revision']
            assert evaluation['evaluated_purls']==67 and evaluation['error_purls']==0 and len(evaluation['unknown_archives'])==12
            Path('/evidence/workflow.json').write_text(json.dumps(result,indent=2)+'\n')
        async with pool.acquire() as connection:
            if '--nexus' in sys.argv:
                stored={'payload_sha256':result['snapshot']['inventory_sha256']}
            else:
                stored=await inventories.save(connection,digest,revision,fixture['real_inventory'])
                await snapshots.save(connection,'6f06012c-1ad9-4c7b-b5b6-27f25a055ce1',digest,revision,stored['payload_sha256'],'https://api.osv.dev/v1/query',evaluation)
            synthetic=copy.deepcopy(evaluation)
            finding=next(p for p in synthetic['packages'] if p['findings'])['findings'][0]
            finding['title']='<img data-xss="1" src=x onerror="window.__jvmXss=1">'
            finding['url']='javascript:window.__jvmXss=1'
            await snapshots.save(connection,'6f06012c-1ad9-4c7b-b5b6-27f25a055ce2',digest,revision,stored['payload_sha256'],'https://example.invalid/synthetic',synthetic)
        runner=web.AppRunner(jvm_report_api.app(pool,'test-only-jvm-viewer-'+'x'*40,viewer=True,linked_ingress='--nexus' in sys.argv))
        await runner.setup();await web.TCPSite(runner,'0.0.0.0',8088).start()
        print('PROTO_GUI_READY',flush=True)
        try:await asyncio.Event().wait()
        finally:await runner.cleanup()
    finally:await pool.close()


def host():
    base=Path(__file__).resolve().parent
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',required=True);parser.add_argument('--nexus',action='store_true');args=parser.parse_args()
    import re
    if not re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run):parser.error('Invalid run')
    evidence=base/'ingress-runs'/args.run;evidence.mkdir(exist_ok=False)
    suffix=uuid.uuid4().hex[:10];pg='osa-jvm-viewer-pg-'+suffix;server='osa-jvm-viewer-api-'+suffix
    label='jvm-viewer-20261121';owned=[]
    def docker(*args,check=True):return subprocess.run(['docker',*args],capture_output=True,text=True,check=check)
    try:
        origin=None
        if args.nexus:
            active=json.loads((base/'ACTIVE-RUN.json').read_text());assert not active.get('avoid_deployment_until_terminal')
            config=str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml')
            assert subprocess.check_output(['kubectl','--kubeconfig',config,'config','current-context'],text=True).strip()=='kind-osa-nexus-e2e'
            node=json.loads(docker('inspect','osa-nexus-e2e-control-plane').stdout)[0]
            address=node['NetworkSettings']['Networks']['kind']['IPAddress'];origin='http://'+address+':31550'
        docker('run','-d','--rm','--name',pg,'--label','osa.test='+label,'--cpus','2','--memory','384m',
               *(('--network','kind') if args.nexus else ()),
               '-p','127.0.0.1:18768:8088','-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:17-alpine');owned.append(pg)
        for _ in range(60):
            if docker('exec',pg,'pg_isready','-U','postgres',check=False).returncode==0:break
            time.sleep(.2)
        else:raise RuntimeError('Own PG unavailable')
        docker('run','-d','--name',server,'--label','osa.test='+label,'--network','container:'+pg,
            '--cpus','1','--memory','512m' if args.nexus else '256m','-v',str(base)+':/test:ro',
            '-v',str(evidence)+':/evidence',*(('-e','OSA_PROTO_NEXUS_ORIGIN='+origin) if args.nexus else ()),
            '--entrypoint','python','osa-proxy:ingress-digest-v32','/test/jvm-gui-check.py','--serve',*(('--nexus',) if args.nexus else ()));owned.append(server)
        for _ in range(900 if args.nexus else 60):
            logs=docker('logs',server,check=False)
            if 'PROTO_GUI_READY' in logs.stdout:break
            state=json.loads(docker('inspect',server).stdout)[0]['State']
            if not state['Running']:
                (evidence/'server-failure.txt').write_text(logs.stdout+logs.stderr);raise RuntimeError(logs.stderr)
            time.sleep(.2)
        else:raise RuntimeError('Viewer failed: '+logs.stderr)
        result=subprocess.run(['node',str(base/'jvm-viewer-check.cjs'),str(evidence)],capture_output=True,text=True,timeout=60)
        (evidence/'browser.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode:raise RuntimeError(result.stderr)
        if args.nexus:verify_ingress(base,evidence)
        print(result.stdout.strip())
    finally:
        for name in reversed(owned):
            inspected=docker('inspect',name,check=False)
            if inspected.returncode:continue
            metadata=json.loads(inspected.stdout)[0]
            assert metadata['Config']['Labels'].get('osa.test')==label
            docker('stop',name)
            docker('rm',name,check=False)
        (evidence/'cleanup.json').write_text(json.dumps({'own_containers':owned,'removed':True})+'\n')


def verify_ingress(base,evidence):
    proof=json.loads((evidence/'workflow.json').read_text());identity=proof['download_receipt']['request_id'];uuid.UUID(identity)
    command=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
    assert subprocess.check_output(command+['config','current-context'],text=True).strip()=='kind-osa-cross'
    pods=json.loads(subprocess.check_output(command+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items']
    ready=[p for p in pods if not p['metadata'].get('deletionTimestamp') and any(c['type']=='Ready' and c['status']=='True' for c in p['status'].get('conditions',[]))];assert len(ready)==1
    script='''import asyncio,asyncpg,os,json,sys,uuid
async def main():
 c=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(120):
   rows=await c.fetch("SELECT a.id::text,a.kind,a.repository,a.subject,a.version,e.phase,e.success,s.id AS scan_id,s.state FROM download_attempts a JOIN download_components d ON d.attempt_id=a.id JOIN events e ON e.observation_id=d.observation_id JOIN scans s ON s.id=e.scan_id WHERE a.id=$1::uuid",uuid.UUID(sys.argv[1]))
   if len(rows)==1 and rows[0]['phase']=='done' and rows[0]['success'] and rows[0]['state']=='done':
    r=dict(rows[0]);assert r['subject']=='org.apache.wicket:wicket-examples' and r['version']=='9.18.0';print(json.dumps({'pass':True,'registration':r}));return
   await asyncio.sleep(.5)
  raise RuntimeError('Ingress registration not reconciled')
 finally:await c.close()
asyncio.run(main())
'''
    done=subprocess.run(command+['exec','-i',ready[0]['metadata']['name'],'--','python','-',identity],input=script,text=True,capture_output=True,timeout=90)
    if done.returncode:raise RuntimeError(done.stderr)
    (evidence/'ingress-db.json').write_text(json.dumps(json.loads(done.stdout),indent=2)+'\n')


if __name__=='__main__':
    asyncio.run(serve()) if '--serve' in sys.argv else host()
