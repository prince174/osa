"""Read-only baseline/candidate equality and timing in one live PG snapshot."""
import ast,json,os,subprocess
from pathlib import Path

base=Path(__file__).resolve().parent
tree=ast.parse((base.parents[1]/'osa.py').read_text(encoding='utf-8'))
new_sql=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and
             any(isinstance(t,ast.Name) and t.id in ('REPOSITORY_SOURCE_OBSERVATIONS_SQL','REPOSITORY_OBSERVATIONS_SQL') for t in n.targets)
             and isinstance(n.value,ast.Constant))
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pod=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items'] if not p['metadata'].get('deletionTimestamp'))
source='NEW_SQL='+repr(new_sql)+'''
import asyncio,asyncpg,aiohttp,os,json,time
OLD_SQL="""SELECT e.repository AS name,s.kind,s.source,count(*) AS downloads,max(e.date) AS last,
 bool_or(starts_with(e.reference,'/repository/' || e.repository || '/')) AS nexus_path,
 bool_or(starts_with(e.reference,'/v2/')) AS registry_path
 FROM events e JOIN scans s ON s.id=e.scan_id GROUP BY e.repository,s.kind,s.source"""
IMAGE_SQL="""SELECT s.subject,count(*) AS downloads,max(e.date) AS last
 FROM events e JOIN scans s ON s.id=e.scan_id WHERE s.kind='image'
 GROUP BY s.subject ORDER BY max(e.date) DESC LIMIT 200"""
def normalize(rows):
 result={}
 for r in rows:
  key=(r['name'],r['kind'],r['source'])
  entry=result.setdefault(key,{'downloads':0,'last':r['last'],'nexus_path':False,'registry_path':False})
  entry['downloads']+=r['downloads'];entry['last']=max(entry['last'],r['last'])
  entry['nexus_path']|=r['nexus_path'];entry['registry_path']|=r['registry_path']
 return result
async def main():
 async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
  start=time.monotonic()
  async with client.get('http://127.0.0.1:8081/api/repositories') as response:
   await response.read();api={'seconds':round(time.monotonic()-start,3),'status':response.status}
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  async with db.transaction(isolation='repeatable_read',readonly=True):
   await db.execute("SET LOCAL statement_timeout='120s'")
   as_of=await db.fetchval('SELECT statement_timestamp()::text')
   start=time.monotonic();old=await db.fetch(OLD_SQL);images=await db.fetch(IMAGE_SQL);baseline=time.monotonic()-start
   start=time.monotonic();new=await db.fetch(NEW_SQL);candidate=time.monotonic()-start
   assert normalize(old)==normalize(new),'Repository aggregation semantics changed'
   merged={}
   for r in new:
    if r['kind']!='image':continue
    e=merged.setdefault(r['subject'],{'downloads':0,'last':r['last']})
    e['downloads']+=r['downloads'];e['last']=max(e['last'],r['last'])
   expected={r['subject']:{'downloads':r['downloads'],'last':r['last']} for r in images}
   actual=dict(sorted(merged.items(),key=lambda item:(item[1]['last'],item[0]),reverse=True)[:200])
   assert expected==actual,'Image inventory counters changed'
   plan=json.loads(await db.fetchval('EXPLAIN (FORMAT JSON) '+NEW_SQL))
  print(json.dumps({'pass':True,'snapshot_as_of':as_of,'api_before':api,
   'events':sum(r['downloads'] for r in new),'baseline_two_queries_seconds':round(baseline,3),
   'candidate_one_query_seconds':round(candidate,3),'source_groups':len(old),
   'repository_scan_groups':len(new),'image_subjects':len(images),'equal_repository_and_image_counters':True,'candidate_plan':plan}))
 finally:await db.close()
asyncio.run(main())
'''
r=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,capture_output=True,text=True,timeout=360)
assert r.returncode==0,r.stderr
value=json.loads(r.stdout)
(base/'ingress-runs/functional/repository-scale-before-after.json').write_text(json.dumps(value,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in value.items() if k!='candidate_plan'}))
