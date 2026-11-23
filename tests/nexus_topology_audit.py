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
proxy=subprocess.check_output(osa+['get','pods','-l','app=osa-proxy','-o','jsonpath={.items[0].metadata.name}'],text=True)
script='''import asyncio,aiohttp,json,urllib.parse
CONFIG=PAYLOAD
async def main():
 rows=[]
 async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('admin',CONFIG['password']),timeout=aiohttp.ClientTimeout(total=30)) as client:
  for kind,name in [('maven','osa-cross-maven'),('npm','osa-cross-npm'),('docker','osa-cross-docker')]:
   async with client.get('http://'+CONFIG['ip']+':31550/service/rest/v1/repositories/'+kind+'/proxy/'+name) as r:
    if r.status!=200:
     rows.append({'repository':name,'kind':kind,'http_status':r.status});continue
    data=await r.json()
   url=urllib.parse.urlsplit(data['proxy']['remoteUrl'])
   rows.append({'repository':name,'kind':kind,'upstream_points_to_osa':url.hostname==CONFIG['osa_ip'],'remote_scheme':url.scheme,'remote_path':url.path})
 print(json.dumps({'read_only':True,'repositories':rows,'scope':'Local kind test clusters only; topology, not fault injection'}))
asyncio.run(main())
'''
script=script.replace('PAYLOAD',repr({'password':secret,'ip':ip,'osa_ip':osa_ip}))
result=subprocess.run(osa+['exec','-i',proxy,'--','python','-'],input=script,text=True,capture_output=True,timeout=120)
if result.returncode:raise RuntimeError('Topology read failed; secret-bearing output suppressed')
proof=json.loads(result.stdout)
proof['complete']=all('http_status' not in row for row in proof['repositories'])
out=root/'test-results/nexus-sla-topology';out.mkdir(parents=True,exist_ok=True)
(out/'result.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(proof))

if not proof['complete']:raise SystemExit(2)
