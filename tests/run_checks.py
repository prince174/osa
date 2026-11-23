"""Run current-image checks against a separate disposable PostgreSQL per test."""
import argparse,json,subprocess,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CHECKS=['ingress-digest-check','cargo-package-check','composer-package-check','composer-pagination-check','composer-unmapped-check','gem-package-check','go-module-check','nuget-package-check','pypi-check','repository-inventory-check','jvm-api-check','jvm-lease-check','jvm-link-check','jvm-poison-check','jvm-retention-check','jvm-snapshots-check','jvm-wal-check','jvm-wal-quarantine-check','jvm-quarantine-ack-check','jvm-quarantine-review-check','jvm-quarantine-purge-check']
def main():
 p=argparse.ArgumentParser();p.add_argument('--image',default='osa-proxy:autotest-current');p.add_argument('--only',choices=CHECKS);a=p.parse_args()
 out=ROOT/'test-results'/time.strftime('%Y%m%d-%H%M%S');out.mkdir(parents=True)
 results=[]
 for check in ([a.only] if a.only else CHECKS):
  name='osa-suite-'+uuid.uuid4().hex[:12]
  def docker(*args,**kw):return subprocess.run(['docker',*args],capture_output=True,text=True,**kw)
  try:
   docker('run','-d','--rm','--name',name,'--label','osa.test=automated-suite','--cpus','2','--memory','384m','-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:17-alpine',check=True)
   r=docker('run','--rm','--network','container:'+name,'--cpus','1','--memory','512m','-e','PYTHONPATH=/app','-e','OSA_ADMIN_TOKEN=test-only-suite-admin-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx','-e','OSA_INGRESS_TOKEN=test-only-suite-ingress-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx','-v',str(ROOT/'benchmarks/nexus-k8s')+':/test:ro','--entrypoint','python',a.image,'/test/'+check+'.py','--inside',timeout=180)
   (out/(check+'.log')).write_text(r.stdout+r.stderr,encoding='utf-8')
   results.append({'check':check,'pass':r.returncode==0});print(check, r.returncode,flush=True)
  finally:
   meta=docker('inspect',name)
   if meta.returncode==0:
    assert json.loads(meta.stdout)[0]['Config']['Labels'].get('osa.test')=='automated-suite'
    docker('stop',name,check=True)
 (out/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
 if not all(r['pass'] for r in results):raise SystemExit(1)
if __name__=='__main__':main()
