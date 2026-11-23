"""Measure exact repository API snapshots during one explicitly named isolated load run."""
import argparse,json,os,re,subprocess
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',required=True);args=parser.parse_args()
assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run)
base=Path(__file__).resolve().parent;directory=base/'ingress-runs'/args.run;directory.mkdir(exist_ok=True)
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pod=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items'] if not p['metadata'].get('deletionTimestamp'))
source='RUN='+repr(args.run)+'''\nimport asyncio,aiohttp,asyncpg,json,os,time
from datetime import datetime,timezone
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'],command_timeout=50)
 samples=[];previous=None
 try:
  async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']},timeout=aiohttp.ClientTimeout(total=55)) as client:
   for index in range(3):
    before=await db.fetchval('SELECT count(*) FROM events')
    progress_before=await db.fetchrow('SELECT registered,analyzed,reused FROM ingress_runs WHERE run_id=$1',RUN)
    start=datetime.now(timezone.utc);clock=time.monotonic()
    async with client.get('http://127.0.0.1:8081/api/repositories') as response:
     status=response.status;body=await response.text()
    seconds=round(time.monotonic()-clock,3)
    after=await db.fetchval('SELECT count(*) FROM events')
    progress_after=await db.fetchrow('SELECT registered,analyzed,reused FROM ingress_runs WHERE run_id=$1',RUN)
    sample={'index':index,'started_utc':start.isoformat(),'status':status,'seconds':seconds,'events_before':before,'events_after':after,
       'progress_before':dict(progress_before) if progress_before else None,'progress_after':dict(progress_after) if progress_after else None}
    if status==200:
     value=json.loads(body);count=sum(r['downloads'] for r in value['routes']);as_of=datetime.fromisoformat(value['counts_as_of'])
     sample.update(route_sum=count,counts_as_of=value['counts_as_of'],cached_same_snapshot=previous is not None and previous==value,
       fresh_during_request=as_of>=start,within_observed_event_bounds=before<=count<=after)
     if as_of>=start:assert before<=count<=after,'Fresh exact snapshot outside observed append-only event bounds'
     assert count<=after,'Snapshot exceeds durable event count'
     previous=value
    samples.append(sample)
    if index<2:await asyncio.sleep(16)
  passed=all(s['status']==200 for s in samples) and samples[1].get('cached_same_snapshot') and samples[2].get('counts_as_of')!=samples[1].get('counts_as_of')
  print(json.dumps({'pass':bool(passed),'run':RUN,'samples':samples,'concurrent_ingestion_observed':any(s['events_after']>s['events_before'] for s in samples),'interval_after_response_seconds':16}))
 finally:await db.close()
asyncio.run(main())
'''
result=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,capture_output=True,text=True,encoding='utf-8',timeout=210)
if result.returncode:raise RuntimeError('Isolated repository monitoring failed; credentials omitted: '+result.stderr[-1000:])
proof=json.loads(result.stdout);(directory/'repository-latency.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
assert proof['pass'],'Repository snapshot monitoring did not pass; evidence retained'
assert proof['concurrent_ingestion_observed'],'No API query overlapped event insertion; do not claim load acceptance'
print(json.dumps({'pass':True,'run':args.run,'seconds':[s['seconds'] for s in proof['samples']],'statuses':[s['status'] for s in proof['samples']],'concurrent_ingestion_observed':True}))
