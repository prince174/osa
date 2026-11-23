"""Pinned disposable RubyGems client -> test Nexus; verify the one new gem event in PG."""
import json,os,subprocess,time
from pathlib import Path

root=Path(__file__).resolve().parent
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pods=json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))
pod=next(p['metadata']['name'] for p in pods['items'] if not p['metadata'].get('deletionTimestamp'))
def inside(source):
    r=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,capture_output=True,text=True,timeout=90)
    assert r.returncode==0,'Read-only PostgreSQL acceptance failed'
    return json.loads(r.stdout)
start=inside('''import asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL']);print(json.dumps(await db.fetchval('SELECT clock_timestamp()::text')));await db.close()
asyncio.run(main())''')
manifest=json.loads((root/'ingress-runs/functional/ruby-client-manifest.json').read_text())
image='ruby@'+manifest['digest']
preexisting=subprocess.run(['docker','image','inspect',image],capture_output=True).returncode==0
ruby="""source='http://127.0.0.1:31550/repository/osa-cross-gem'
File.write('/tmp/osa-gemrc',"http_timeout: 180\n")
abort('gem fetch failed') unless system('gem','fetch','rack','--version','2.2.3','--clear-sources','--source',source,'--platform','ruby','--config-file','/tmp/osa-gemrc')
puts JSON.generate({name:'rack',version:'2.2.3',sha256:Digest::SHA256.file('rack-2.2.3.gem').hexdigest})"""
command=['docker','run','--rm','--name','osa-gem-standard-check','--label','osa.test=gem-standard','--cpus','1','--memory','1g','--memory-swap','2g',
         '--network','container:osa-nexus-e2e-control-plane','--workdir','/tmp',image,'ruby','-rjson','-rdigest','-e',ruby]
try:
    r=subprocess.run(command,capture_output=True,text=True,timeout=480)
except subprocess.TimeoutExpired:
    found=subprocess.run(['docker','inspect','osa-gem-standard-check'],capture_output=True,text=True)
    if found.returncode==0 and json.loads(found.stdout)[0]['Config']['Labels'].get('osa.test')=='gem-standard':
        subprocess.run(['docker','rm','--force','osa-gem-standard-check'],check=True,capture_output=True)
    failure=root/'ingress-runs/gem-20261120-a/standard-gem-client-timeout.json'
    failure.write_text(json.dumps({'pass':False,'timeout_seconds':480,'own_client_cleaned_up':True}),encoding='utf-8')
    raise SystemExit('RubyGems client timed out; own container cleaned up; evidence saved')
assert r.returncode==0,'Standard RubyGems client failed: '+r.stderr[-500:]
receipt=json.loads(r.stdout.splitlines()[-1])
expected=json.loads((root/'ingress-runs/gem-20261120-a/package-evidence.json').read_text())['receipts'][0]['sha256']
assert receipt['name']=='rack' and receipt['version']=='2.2.3' and receipt['sha256']==expected
source='START='+repr(start)+'''\nimport asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(60):
   rows=await db.fetch("""SELECT a.id::text,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
     FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
     JOIN scans s ON s.id=e.scan_id WHERE a.date>=$1::text::timestamptz AND a.repository='osa-cross-gem' AND a.subject='rack'""",START)
   if len(rows)==1 and rows[0]['phase']=='done':break
   await asyncio.sleep(1)
  assert len(rows)==1 and rows[0]['resolved'] and rows[0]['success'] and rows[0]['state']=='done' and rows[0]['kind']=='gem'
  print(json.dumps([dict(row) for row in rows]))
 finally:await db.close()
asyncio.run(main())'''
rows=inside(source)
evidence={'pass':True,'image':image,'image_preexisting':preexisting,'client_memory_limit_mib':1024,'source':'http://127.0.0.1:31550/repository/osa-cross-gem',
          'client_receipt':receipt,'database_rows':rows,'gem_code_executed':False}
destination=root/'ingress-runs/gem-20261120-a/standard-gem-client.json'
destination.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'new_gem_events':len(rows),'scan_id':rows[0]['scan_id'],'sha256':receipt['sha256']}))
