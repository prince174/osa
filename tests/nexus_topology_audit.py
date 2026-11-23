"""Read-only topology audit of the two explicitly named local kind clusters."""
import json,os,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
osa=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
nexus=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml'),'-n','osa']
for cmd,context in ((osa,'kind-osa-cross'),(nexus,'kind-osa-nexus-e2e')):
 assert subprocess.check_output(cmd+['config','current-context'],text=True).strip()==context
node=json.loads(subprocess.check_output(nexus+['get','node','osa-nexus-e2e-control-plane','-o','json'],text=True))
ip=next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP')
node=json.loads(subprocess.check_output(osa+['get','node','osa-cross-control-plane','-o','json'],text=True))
osa_ip=next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP')
pod=subprocess.check_output(nexus+['get','pods','-l','app=benchmark-nexus','-o','jsonpath={.items[0].metadata.name}'],text=True)
secret=subprocess.run(nexus+['exec',pod,'--','cat','/nexus-data/admin.password'],capture_output=True,text=True,check=True).stdout.strip()
# Query the owning Nexus process, bypassing the public artifact-only ingress.
# curl configuration is passed over stdin: credentials never appear in argv.
import base64, urllib.parse, datetime
header='Authorization: Basic '+base64.b64encode(('admin:'+secret).encode()).decode()
rows=[]
for kind,name in [('maven','osa-cross-maven'),('npm','osa-cross-npm'),('docker','osa-cross-docker')]:
    endpoint='http://127.0.0.1:8081/service/rest/v1/repositories/'+kind+'/proxy/'+name
    config='silent\nshow-error\nmax-time = 30\nheader = '+json.dumps(header)+'\nurl = '+json.dumps(endpoint)+'\nwrite-out = "\\n%{http_code}"\n'
    response=subprocess.run(nexus+['exec','-i',pod,'--','curl','--config','-'],input=config,text=True,capture_output=True,timeout=45)
    if response.returncode:raise RuntimeError('Local Nexus read failed; credential-bearing output suppressed')
    body,status=response.stdout.rsplit('\n',1)
    if status!='200':
        rows.append({'repository':name,'kind':kind,'http_status':int(status)});continue
    data=json.loads(body)
    url=urllib.parse.urlsplit(data['proxy']['remoteUrl'])
    rows.append({'repository':name,'kind':kind,'upstream_points_to_osa':url.hostname==osa_ip,'remote_scheme':url.scheme,'remote_path':url.path})
proof={'read_only':True,'repositories':rows,'complete':all('http_status' not in row for row in rows),
       'scope':'Local kind test clusters only; localhost Nexus REST topology, not fault injection',
       'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
out=root/'test-results'/('nexus-sla-topology-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f'));out.mkdir(parents=True,exist_ok=False)
(out/'result.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(proof))

if not proof['complete']:raise SystemExit(2)
