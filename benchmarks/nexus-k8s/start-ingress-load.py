import argparse
import json
import os
import re
from pathlib import Path
import subprocess


parser = argparse.ArgumentParser()
parser.add_argument('--run',required=True)
parser.add_argument('--count',required=True,type=int)
parser.add_argument('--concurrency',type=int,default=48)
parser.add_argument('--name',default='library/hello-world')
parser.add_argument('--digest',default='sha256:d1a8d0a4eeb63aff09f5f34d4d80505e0ba81905f36158cc3970d8e07179e59e')
args = parser.parse_args()
assert 0<args.count<=1000000 and 0<args.concurrency<=256
assert args.run.replace('-','').isalnum() and len(args.run)<45
assert re.fullmatch(r'[a-z0-9][a-z0-9_./-]{0,254}',args.name) and all(p not in ('','.','..') for p in args.name.split('/'))
assert re.fullmatch(r'sha256:[a-f0-9]{64}',args.digest)
kube = str(Path(os.environ['TEMP'])/'osa-cross-cluster'/'osa-cross.yaml')
prefix = ['kubectl','--kubeconfig',kube,'-n','osa']
assert 'osa-cross' in subprocess.check_output(prefix+['config','current-context'],text=True)


def apply(manifest):
    subprocess.run(prefix+['apply','-f','-'],input=json.dumps(manifest),text=True,check=True)


pod = 'osa-load-'+args.run
node = json.loads(subprocess.check_output(['docker','inspect','osa-nexus-e2e-control-plane'],text=True))[0]
address = next(iter(node['NetworkSettings']['Networks'].values()))['IPAddress']
apply({'apiVersion':'v1','kind':'PersistentVolumeClaim','metadata':{'name':'osa-ingress-load-evidence','namespace':'osa'},'spec':{
    'accessModes':['ReadWriteOnce'],'resources':{'requests':{'storage':'5Gi'}}}})
apply({'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':pod,'namespace':'osa'},'data':{
    'ingress-million.py':Path(__file__).with_name('ingress-million.py').read_text(encoding='utf-8')}})
manifest = {'apiVersion':'v1','kind':'Pod','metadata':{'name':pod,'namespace':'osa','labels':{'app':'osa-ingress-load','osa-run':args.run}},'spec':{
    'restartPolicy':'Never','automountServiceAccountToken':False,'activeDeadlineSeconds':21600,
    'securityContext':{'runAsNonRoot':True,'runAsUser':10001,'fsGroup':10001},
    'containers':[{'name':'client','image':'osa-proxy:ingress-digest-v32','imagePullPolicy':'IfNotPresent',
        'command':['python','/test/ingress-million.py','--entry',f'http://{address}:31551','--run',args.run,'--count',str(args.count),'--concurrency',str(args.concurrency),'--name',args.name,'--digest',args.digest],
        'env':[{'name':'DATABASE_URL','valueFrom':{'secretKeyRef':{'name':'osa-secrets','key':'DATABASE_URL'}}}],
        'resources':{'requests':{'cpu':'250m','memory':'256Mi'},'limits':{'memory':'768Mi'}},
        'volumeMounts':[{'name':'script','mountPath':'/test','readOnly':True},{'name':'evidence','mountPath':'/evidence'}]}],
    'volumes':[{'name':'script','configMap':{'name':pod}},{'name':'evidence','persistentVolumeClaim':{'claimName':'osa-ingress-load-evidence'}}]}}
apply(manifest)
print(json.dumps({'pod':pod,'run':args.run,'count':args.count,'concurrency':args.concurrency}))
