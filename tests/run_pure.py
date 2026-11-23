"""No-network parser/process checks against the freshly built image."""
import argparse,json,subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--image',default='osa-proxy:autotest-current');a=p.parse_args()
out=root/'test-results'/('pure-'+time.strftime('%Y%m%d-%H%M%S'));out.mkdir(parents=True)
results=[]
for check in ('jvm-inventory-check','jvm-target-check','jvm-worker-config-check','jvm-process-check'):
 result=subprocess.run(['docker','run','--rm','--network','none','--cpus','1','--memory','512m','-e','PYTHONPATH=/app','-v',str(root/'benchmarks/nexus-k8s')+':/test:ro','--entrypoint','python',a.image,'/test/'+check+'.py'],capture_output=True,text=True,timeout=60)
 (out/(check+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
 results.append({'check':check,'pass':result.returncode==0});print(check,result.returncode)
(out/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
if not all(item['pass'] for item in results):raise SystemExit(1)
