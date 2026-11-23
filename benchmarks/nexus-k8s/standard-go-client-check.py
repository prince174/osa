"""Pinned disposable Go client -> test Nexus; verify the one new ZIP event in PG."""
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
image='golang@sha256:1ae0735f00daffa3aaf1363a5184c0d2dc55c78e3db4ec70241cdac97bf84b59'
command=['docker','run','--rm','--name','osa-go-standard-check','--label','osa.test=go-standard','--cpus','1','--memory','512m',
         '--network','container:osa-nexus-e2e-control-plane','-e','GOPROXY=http://127.0.0.1:31550/repository/osa-cross-go',
         '-e','GOTOOLCHAIN=local','-e','GOSUMDB=sum.golang.org',image,'go','mod','download','-json','golang.org/x/text@v0.3.7']
r=subprocess.run(command,capture_output=True,text=True,timeout=180)
assert r.returncode==0,'Standard Go client failed'
receipt=json.loads(r.stdout)
assert receipt['Path']=='golang.org/x/text' and receipt['Version']=='v0.3.7' and receipt['Sum'].startswith('h1:')
source='START='+repr(start)+'''\nimport asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(60):
   rows=await db.fetch("""SELECT a.id::text,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
     FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
     JOIN scans s ON s.id=e.scan_id WHERE a.date>=$1::text::timestamptz AND a.repository='osa-cross-go' AND a.subject='golang.org/x/text'""",START)
   if len(rows)==1 and rows[0]['phase']=='done':break
   await asyncio.sleep(1)
  assert len(rows)==1 and rows[0]['resolved'] and rows[0]['success'] and rows[0]['state']=='done' and rows[0]['kind']=='go'
  print(json.dumps([dict(row) for row in rows]))
 finally:await db.close()
asyncio.run(main())'''
rows=inside(source)
evidence={'pass':True,'image':image,'goproxy':'http://127.0.0.1:31550/repository/osa-cross-go',
          'gosumdb':'sum.golang.org','client_receipt':receipt,'database_rows':rows,'module_code_executed':False}
destination=root/'ingress-runs/go-module-20261120-a/standard-go-client.json'
destination.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'new_zip_events':len(rows),'scan_id':rows[0]['scan_id'],'sum':receipt['Sum']}))
