"""Repair only the three named local test Nexus remotes after kind IP drift.

Run deploy-ingress.py first to reconcile the OSA certificate and source allowlist.
Secrets are read into memory and sent over kubectl stdin, never argv or logs.
"""
import base64
import argparse
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-cold',action='store_true')
    parser.add_argument('--maven-version')
    parser.add_argument('--npm-version')
    parser.add_argument('--only',choices=['both','maven','npm'],default='both')
    args=parser.parse_args()
    if args.verify_cold:
        if args.only in ('both','maven') and not args.maven_version:
            parser.error('Specify --maven-version not already cached in the test Nexus')
        if args.only in ('both','npm') and not args.npm_version:
            parser.error('Specify --npm-version not already cached in the test Nexus')
    active = json.loads((ROOT/'ACTIVE-RUN.json').read_text(encoding='utf-8'))
    assert not active.get('avoid_deployment_until_terminal'), 'Another run is active'
    osa = ['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
    nexus = ['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml'),'-n','osa']
    for command, expected in [(osa,'kind-osa-cross'),(nexus,'kind-osa-nexus-e2e')]:
        assert subprocess.check_output(command+['config','current-context'],text=True).strip()==expected
    def node_ip(command, name):
        node=json.loads(subprocess.check_output(command+['get','node',name,'-o','json'],text=True))
        return next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP' and ':' not in a['address'])
    osa_ip=node_ip(osa,'osa-cross-control-plane')
    nexus_ip=node_ip(nexus,'osa-nexus-e2e-control-plane')
    pod=subprocess.check_output(nexus+['get','pods','-l','app=benchmark-nexus','-o','jsonpath={.items[0].metadata.name}'],text=True)
    password=subprocess.run(nexus+['exec',pod,'--','cat','/nexus-data/admin.password'],capture_output=True,text=True)
    assert password.returncode==0, 'Initial test Nexus password unavailable; no configuration changed'
    certificate=json.loads(subprocess.check_output(osa+['get','secret','cross-osa-tls','-o','json'],text=True))
    config={'password':password.stdout.strip(),'certificate':base64.b64decode(certificate['data']['tls.crt']).decode(),
            'osa_ip':osa_ip,'nexus_ip':nexus_ip,'verify_cold':args.verify_cold,
            'maven_version':args.maven_version,'npm_version':args.npm_version,'only':args.only}
    script='''import asyncio,aiohttp,json,hashlib,uuid,time,os
import asyncpg
CONFIG=PAYLOAD
async def main():
 base='http://'+CONFIG['nexus_ip']+':31550/service/rest/v1'
 evidence=[]
 async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('admin',CONFIG['password']),timeout=aiohttp.ClientTimeout(total=60)) as client:
  async with client.post(base+'/security/ssl/truststore',data=CONFIG['certificate'],headers={'Content-Type':'text/plain'}) as r:
   assert r.status in (201,409), ('Truststore update failed',r.status)
  for kind,name,path in [('maven','osa-cross-maven','/maven/'),('npm','osa-cross-npm','/npm/'),('docker','osa-cross-docker','/')]:
   endpoint=base+'/repositories/'+kind+'/proxy/'+name
   async with client.get(endpoint) as r:
    assert r.status==200,('Repository read failed',name,r.status)
    repository=await r.json()
   previous=repository['proxy']['remoteUrl']
   target='https://'+CONFIG['osa_ip']+':32443'+path
   repository['proxy']['remoteUrl']=target
   # Explicitly preserve certificate verification and enable the managed truststore.
   repository.setdefault('httpClient',{}).setdefault('connection',{})['useTrustStore']=True
   async with client.put(endpoint,json=repository) as r:
    assert r.status==204,('Repository update failed',name,r.status)
   async with client.get(endpoint) as r:
    assert r.status==200
    saved=await r.json()
    assert saved['proxy']['remoteUrl']==target and saved['httpClient']['connection']['useTrustStore']
   evidence.append({'repository':name,'previous':previous,'remote':target,'truststore':True})
   async with client.post(base+'/repositories/'+name+'/invalidate-cache',headers={'Content-Type':'application/json'}) as r:
    assert r.status==204,('Metadata invalidation failed',name,r.status)
  cold=[]
  if CONFIG['verify_cold']:
   db=await asyncpg.connect(os.environ['DATABASE_URL'])
   entry='http://'+CONFIG['nexus_ip']+':31550'
   run='cold-remotes-'+uuid.uuid4().hex[:16]
   try:
    cases=[('maven','osa-cross-maven','org.apache.commons','commons-text',CONFIG['maven_version']),
           ('npm','osa-cross-npm',None,'is-number',CONFIG['npm_version'])]
    for kind,repo,group,name,version in cases:
     if CONFIG['only'] not in ('both',kind):continue
     query={'repository':repo,'name':name,'version':version}
     if group:query['group']=group
     async with client.get(base+'/search/assets',params=query) as r:
      assert r.status==200,('Asset inspection failed',r.status)
      before=await r.json()
      assert not before['items'] and not before.get('continuationToken'), ('Cold fixture already cached',name)
     subject=group+':'+name if group else name
     prior=await db.fetchval('SELECT count(*) FROM events e JOIN scans s ON s.id=e.scan_id WHERE s.kind=$1 AND s.subject=$2 AND s.version=$3 AND e.repository=$4',kind,subject,version,'maven-central' if group else 'npm-registry')
     if kind=='maven':
      artifact=entry+'/repository/'+repo+'/'+group.replace('.','/')+'/'+name+'/'+version+'/'+name+'-'+version+'.jar'
      async with client.get(artifact+'.sha1') as r:
       assert r.status==200,('Cold checksum failed',r.status)
       expected=(await r.text()).strip().split()[0]
     else:
      async with client.get(entry+'/repository/'+repo+'/'+name) as r:
       assert r.status==200,('Cold npm metadata failed',r.status)
       metadata=await r.json()
       if 'dist' not in metadata:metadata=metadata['versions'][version]
       expected=metadata['dist']['shasum'];artifact=metadata['dist']['tarball']
       assert artifact.startswith(entry+'/repository/'+repo+'/'), 'Tarball bypasses test Nexus'
     async with client.get(artifact+'?osa_run='+run+'&osa_attempt='+str(len(cold)),allow_redirects=False) as r:
      body=await r.read();assert r.status==200,('Cold artifact failed',name,r.status)
      assert hashlib.sha1(body).hexdigest()==expected
      receipt=uuid.UUID(r.headers['X-OSA-Request-ID'])
     print(json.dumps({'checkpoint':True,'run':run,'subject':subject,'version':version,'receipt':str(receipt),'nexus_cached_before':False,'http_status':200,'sha1_verified':True}),flush=True)
     deadline=time.monotonic()+120
     while time.monotonic()<deadline:
      row=await db.fetchrow('SELECT e.phase,e.success,s.id AS scan_id,s.state FROM download_components c JOIN events e ON e.observation_id=c.observation_id JOIN scans s ON s.id=e.scan_id WHERE c.attempt_id=$1',receipt)
      if row and row['phase']=='done' and row['state']=='done':break
      await asyncio.sleep(1)
     assert row and row['success'] and row['state']=='done', ('Cold analysis failed',subject)
     upstream=await db.fetchval('SELECT count(*) FROM events e JOIN scans s ON s.id=e.scan_id WHERE s.kind=$1 AND s.subject=$2 AND s.version=$3 AND e.repository=$4',kind,subject,version,'maven-central' if group else 'npm-registry')
     assert upstream>prior, 'No new OSA upstream observation on cache miss'
     for _ in range(60):
      async with client.get(base+'/search/assets',params=query) as r:
       assert r.status==200
       if (await r.json())['items']:break
      await asyncio.sleep(1)
     else:raise AssertionError('Downloaded artifact not indexed in Nexus within 60 seconds')
     async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as api:
      async with api.get('http://127.0.0.1:8081/api/reports/'+str(row['scan_id'])) as r:
       assert r.status==200
       report=await r.json();assert report['state']=='done' and report['subject']==subject
     cold.append({'kind':kind,'subject':subject,'version':version,'receipt':str(receipt),'bytes':len(body),'sha1':expected,'new_upstream_observations':upstream-prior,'scan_id':row['scan_id'],'findings':len(report['findings']),'nexus_cached_before':False,'nexus_cached_after':True})
   finally:await db.close()
 print(json.dumps({'pass':True,'remotes':evidence,'cold_checks':cold}))
try:
 asyncio.run(main())
except Exception as exc:
 print(json.dumps({'error':type(exc).__name__,'detail':str(exc) if isinstance(exc,AssertionError) else 'Request failed; no credential-bearing traceback emitted'}))
 raise SystemExit(1)'''.replace('PAYLOAD',repr(config))
    proxy=subprocess.check_output(osa+['get','pods','-l','app=osa-proxy','-o','jsonpath={.items[0].metadata.name}'],text=True)
    result=subprocess.run(osa+['exec','-i',proxy,'--','python','-'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=240)
    lines=result.stdout.strip().splitlines()
    checkpoints=[json.loads(line) for line in lines[:-1]]
    if checkpoints:
        with (ROOT/'ingress-runs/functional/nexus-cold-receipts.jsonl').open('a',encoding='utf-8') as output:
            for checkpoint in checkpoints:
                assert checkpoint.get('checkpoint') is True
                output.write(json.dumps(checkpoint)+'\n')
    if result.returncode:
        # Do not echo the injected script or traceback source lines containing secrets.
        try:
            failure=json.loads(lines[-1])
            assert set(failure)=={'error','detail'}
        except (ValueError,AssertionError,IndexError):
            failure={'error':'RecoveryFailed','detail':'Inspect API status without printing credentials'}
        raise SystemExit(json.dumps(failure))
    evidence=json.loads(lines[-1])
    filename='nexus-remotes-cold-'+args.only+'.json' if config['verify_cold'] else 'nexus-remotes-recovery.json'
    (ROOT/'ingress-runs/functional'/filename).write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(evidence))


if __name__=='__main__':
    main()
