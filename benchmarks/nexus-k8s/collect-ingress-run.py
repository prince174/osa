"""Follow one Kubernetes load run, preserve metrics and copy terminal evidence locally."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import time

parser = argparse.ArgumentParser()
parser.add_argument('--run',required=True)
args = parser.parse_args()
assert args.run.replace('-','').isalnum()
root = Path(__file__).resolve().parent/'ingress-runs'/args.run
root.mkdir(parents=True,exist_ok=True)
configs = {'osa':str(Path(os.environ['TEMP'])/'osa-cross-cluster'/'osa-cross.yaml'),
           'nexus':str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml')}
nodes = {'osa':'osa-cross-control-plane','nexus':'osa-nexus-e2e-control-plane'}
pod = 'osa-load-'+args.run
prefix = ['kubectl','--kubeconfig',configs['osa'],'-n','osa']
reader = {'apiVersion':'v1','kind':'Pod','metadata':{'name':'osa-ingress-evidence','namespace':'osa'},'spec':{
    'restartPolicy':'Always','automountServiceAccountToken':False,
    'securityContext':{'runAsNonRoot':True,'runAsUser':10001,'fsGroup':10001},
    'containers':[{'name':'reader','image':'osa-proxy:ingress-digest-v3','command':['sleep','infinity'],
        'resources':{'requests':{'cpu':'5m','memory':'16Mi'},'limits':{'memory':'64Mi'}},
        'volumeMounts':[{'name':'data','mountPath':'/evidence','readOnly':True}]}],
    'volumes':[{'name':'data','persistentVolumeClaim':{'claimName':'osa-ingress-load-evidence'}}]}}
exists = subprocess.check_output(prefix+['get','pod','osa-ingress-evidence','--ignore-not-found','-o','name'],text=True)
if not exists.strip():
    subprocess.run(prefix+['apply','-f','-'],input=json.dumps(reader),text=True,check=True)
peaks = {}
started = time.monotonic()


def stats(cluster):
    data = json.loads(subprocess.check_output(['kubectl','--kubeconfig',configs[cluster],'get','--raw',
        '/api/v1/nodes/'+nodes[cluster]+'/proxy/stats/summary'],text=True,timeout=20))
    values = []
    for entry in data.get('pods',[]):
        ref = entry['podRef']; name = ref['name']
        accepted = (name.startswith(('osa-proxy-','osa-image-worker-','osa-maven-worker-','osa-trivy-updater-','osa-postgres-','cross-osa-nginx-')) or name==pod) if cluster=='osa' else name.startswith(('benchmark-nexus-','osa-ingress-nginx-'))
        if ref['namespace']!='osa' or not accepted:
            continue
        values.append({'cluster':cluster,'pod':name,'cpu_mcores':round(entry.get('cpu',{}).get('usageNanoCores',0)/1e6,2),
                       'ram_mib':round(entry.get('memory',{}).get('workingSetBytes',0)/1048576,2)})
    return values


with ThreadPoolExecutor(max_workers=2) as executor, (root/'resources.jsonl').open('a',encoding='utf-8',buffering=1) as output:
    while True:
        values = []
        for cluster,job in [(cluster,executor.submit(stats,cluster)) for cluster in configs]:
            try:
                values.extend(job.result())
            except Exception as exc:
                output.write(json.dumps({'seconds':time.monotonic()-started,'metrics_error':cluster+': '+str(exc)})+'\n')
        for item in values:
            peak = peaks.setdefault(item['cluster']+'/'+item['pod'],{'cpu_mcores':0,'ram_mib':0})
            for key in peak:
                peak[key] = max(peak[key],item[key])
        output.write(json.dumps({'seconds':round(time.monotonic()-started,3),'pods':values})+'\n')
        status = json.loads(subprocess.check_output(prefix+['get','pod',pod,'-o','json'],text=True))['status']
        logs = subprocess.check_output(prefix+['logs',pod,'--tail=1'],text=True,stderr=subprocess.DEVNULL).strip() if status.get('containerStatuses') and status['containerStatuses'][0].get('state',{}).get('running') else ''
        if logs:
            print(logs[:1200],flush=True)
        if status['phase'] in ('Succeeded','Failed'):
            break
        time.sleep(10)
subprocess.run(prefix+['wait','--for=condition=Ready','pod/osa-ingress-evidence','--timeout=60s'],check=True)
subprocess.run(prefix+['cp','osa-ingress-evidence:/evidence/'+args.run+'/.','.'],cwd=root,check=True)
(root/'resource-peaks.json').write_text(json.dumps(peaks,indent=2))
if not (root/'result.json').exists():
    logs = subprocess.check_output(prefix+['logs',pod],text=True)
    (root/'client.log').write_text(logs)
    raise RuntimeError('Load run failed before writing result.json; inspect saved client.log')
result = json.loads((root/'result.json').read_text())
result['resource_peaks'] = peaks
(root/'result.json').write_text(json.dumps(result,indent=2))
with (root/'REPORT.md').open('a',encoding='utf-8') as report:
    report.write('\n## Measured resource peaks\n\n| Pod | CPU mcores | RAM MiB |\n|---|---:|---:|\n')
    for name,peak in peaks.items():
        report.write(f"| {name} | {peak['cpu_mcores']} | {peak['ram_mib']} |\n")
print(json.dumps({'run':args.run,'pass':result['pass'],'count':result['count'],'outcomes':result['outcomes'],'reconciliation':result['reconciliation'],'evidence':str(root)}),flush=True)
if not result['pass']:
    raise SystemExit(1)
