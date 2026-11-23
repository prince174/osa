"""Two bounded read-only EXPLAIN ANALYZE/BUFFERS passes on only the isolated OSA stand."""
import argparse,json,os,re,subprocess,threading,time
from datetime import datetime,timezone
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',required=True);parser.add_argument('--io-timing',action='store_true');args=parser.parse_args()
assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run)
base=Path(__file__).resolve().parent;directory=base/'ingress-runs'/args.run;directory.mkdir(exist_ok=True)
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pod=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items']
    if not p['metadata'].get('deletionTimestamp') and any(v['type']=='Ready' and v['status']=='True' for v in p['status'].get('conditions',[])))
source='ENABLE_IO='+repr(args.io_timing)+'''\nimport asyncio,asyncpg,json,os,time,hashlib,osa
from datetime import datetime,timezone
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'],command_timeout=50)
 try:
  profiles=[]
  async with db.transaction(readonly=True):
   await db.execute("SET LOCAL statement_timeout='45s'")
   assert await db.fetchval('SHOW transaction_read_only')=='on'
   original_io_timing=await db.fetchval('SHOW track_io_timing')
   if ENABLE_IO and await db.fetchval('SELECT rolsuper FROM pg_roles WHERE rolname=current_user'):
    await db.execute('SET LOCAL track_io_timing=on')
   settings={name:await db.fetchval('SHOW '+name) for name in ('server_version','block_size','work_mem','shared_buffers','track_io_timing','max_parallel_workers_per_gather','jit')}
   table=await db.fetchrow("""SELECT c.relpages,c.relallvisible,c.reltuples,pg_relation_size(c.oid) AS heap_bytes,
    pg_total_relation_size(c.oid) AS total_bytes,s.n_live_tup,s.n_dead_tup,s.n_mod_since_analyze,s.last_autoanalyze,s.last_autovacuum
    FROM pg_class c JOIN pg_stat_all_tables s ON s.relid=c.oid WHERE c.oid='events'::regclass""")
   indexes=await db.fetch("SELECT indexname,indexdef FROM pg_indexes WHERE schemaname='public' AND tablename='events' ORDER BY indexname")
   for number in range(2):
    started=datetime.now(timezone.utc).isoformat();clock=time.monotonic()
    plan=json.loads(await db.fetchval('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+osa.REPOSITORY_OBSERVATIONS_SQL,timeout=48))[0]
    profiles.append({'number':number,'started_utc':started,'finished_utc':datetime.now(timezone.utc).isoformat(),'wall_seconds':round(time.monotonic()-clock,3),'explain':plan})
  restored_io_timing=await db.fetchval('SHOW track_io_timing');assert restored_io_timing==original_io_timing
  print(json.dumps({'pass':True,'read_only':True,'original_io_timing':original_io_timing,'restored_io_timing':restored_io_timing,'io_timing_requested':ENABLE_IO,'statement_timeout_seconds':45,'sql_sha256':hashlib.sha256(osa.REPOSITORY_OBSERVATIONS_SQL.encode()).hexdigest(),
    'settings':settings,'events_table':dict(table),'indexes':[dict(v) for v in indexes],'profiles':profiles,'os_cache_flushed':False},default=str))
 finally:await db.close()
asyncio.run(main())
'''
stop=threading.Event()
def resources():
    with (directory/'resources.jsonl').open('w',encoding='utf-8') as output:
        while not stop.is_set():
            row={'utc':datetime.now(timezone.utc).isoformat()}
            try:
                summary=json.loads(subprocess.check_output(c+['get','--raw','/api/v1/nodes/osa-cross-control-plane/proxy/stats/summary'],text=True,timeout=10,stderr=subprocess.DEVNULL))
                row['pods']=[{'name':v['podRef']['name'],'cpu_mcores':round(v.get('cpu',{}).get('usageNanoCores',0)/1e6,2),
                    'ram_mib':round(v.get('memory',{}).get('workingSetBytes',0)/1048576,2)} for v in summary.get('pods',[]) if v['podRef']['namespace']=='osa' and v['podRef']['name'].startswith(('osa-proxy-','osa-postgres-'))]
            except Exception as error:row['error']=type(error).__name__
            output.write(json.dumps(row)+'\n');output.flush();stop.wait(2)
thread=threading.Thread(target=resources);thread.start()
try:
    result=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,text=True,capture_output=True,encoding='utf-8',timeout=125)
finally:stop.set();thread.join(timeout=12)
if result.returncode:
    (directory/'failure.json').write_text(json.dumps({'pass':False,'returncode':result.returncode,'error':'Bounded read-only profiling failed; inspect stand logs'},indent=2),encoding='utf-8')
    raise RuntimeError('Repository profiling failed; no mutation was requested')
proof=json.loads(result.stdout);(directory/'profile.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
summary=[]
for entry in proof['profiles']:
    plan=entry['explain'];node=plan['Plan']
    summary.append({'wall_seconds':entry['wall_seconds'],'execution_ms':plan['Execution Time'],'estimated_rows':node['Plan Rows'],'actual_rows':node['Actual Rows'],
        'shared_hits':node.get('Shared Hit Blocks',0),'shared_reads':node.get('Shared Read Blocks',0),'temp_writes':node.get('Temp Written Blocks',0),
        'io_timings':{k:v for k,v in node.items() if k.endswith(('Read Time','Write Time'))},'jit':plan.get('JIT')})
(directory/'summary.json').write_text(json.dumps({'pass':True,'read_only':True,'profiles':summary,'settings':proof['settings'],'events_table':proof['events_table']},indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'read_only':True,'profiles':summary}))
