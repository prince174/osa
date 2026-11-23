"""Deploy only to the two explicitly named local test kind clusters."""
import base64
import hashlib
import json
import os
import re
import ipaddress
from datetime import datetime, timedelta, timezone
import secrets
import subprocess
from pathlib import Path
from composer_catalog import validate_catalog

ROOT = Path(__file__).resolve().parents[2]
OSA = str(Path(os.environ['TEMP'])/'osa-cross-cluster'/'osa-cross.yaml')
NEXUS = str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml')
IMAGE = os.getenv('OSA_TEST_IMAGE','osa-proxy:ingress-digest-v32')


def kubectl(config, *args, payload=None):
    return subprocess.check_output(['kubectl','--kubeconfig',config,'-n','osa',*args],
                                   input=None if payload is None else json.dumps(payload),text=True,encoding='utf-8')


def apply(config, manifest):
    kubectl(config,'apply','-f','-',payload=manifest)


def main():
    # Reject invalid configuration before the first Kubernetes call or any mutation.
    bindings_file=os.getenv('OSA_TEST_COMPOSER_BINDINGS_FILE')
    bindings_checksum=None
    if bindings_file:
        with Path(bindings_file).open('rb') as stream:raw=stream.read(4*1024*1024+1)
        if len(raw)>4*1024*1024:raise ValueError('Composer catalog exceeds 4 MiB')
        bindings=validate_catalog(json.loads(raw))
        bindings_checksum=hashlib.sha256(json.dumps(bindings,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert 'osa-cross' in kubectl(OSA,'config','current-context')
    assert 'osa-nexus-e2e' in kubectl(NEXUS,'config','current-context')
    def node_address(config, name):
        node = json.loads(kubectl(config,'get','node',name,'-o','json'))
        return next(a['address'] for a in node['status']['addresses']
                    if a['type']=='InternalIP' and ipaddress.ip_address(a['address']).version==4)
    address = node_address(OSA,'osa-cross-control-plane')
    nexus_address = node_address(NEXUS,'osa-nexus-e2e-control-plane')
    if bindings_file:
        kubectl(OSA,'patch','configmap','osa-config','--type','merge','--patch',json.dumps({'data':{'OSA_COMPOSER_DIST_BINDINGS':json.dumps(bindings)}}))
    # Reuse this dedicated token on subsequent deployments; never print it or put it in argv/files.
    exists = kubectl(OSA,'get','secret','osa-ingress-secret','--ignore-not-found','-o','json').strip()
    token = base64.b64decode(json.loads(exists)['data']['token']).decode() if exists else secrets.token_hex(32)
    for config in (OSA,NEXUS):
        apply(config,{'apiVersion':'v1','kind':'Secret','metadata':{'name':'osa-ingress-secret','namespace':'osa'},'stringData':{'token':token}})
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    cert = json.loads(kubectl(OSA,'get','secret','cross-osa-tls','-o','json'))['data']['tls.crt']
    parsed = x509.load_pem_x509_certificate(base64.b64decode(cert))
    try:
        names = parsed.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        valid_address = ipaddress.ip_address(address) in names.get_values_for_type(x509.IPAddress)
    except x509.ExtensionNotFound:
        valid_address = False
    if not valid_address or parsed.not_valid_after_utc < datetime.now(timezone.utc)+timedelta(days=1):
        key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
        subject = x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME,address)])
        now = datetime.now(timezone.utc)
        replacement = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]),critical=False)
            .sign(key,hashes.SHA256()))
        pem = replacement.public_bytes(serialization.Encoding.PEM).decode()
        private = key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                   serialization.NoEncryption()).decode()
        apply(OSA,{'apiVersion':'v1','kind':'Secret','metadata':{'name':'cross-osa-tls','namespace':'osa'},
                   'type':'kubernetes.io/tls','stringData':{'tls.crt':pem,'tls.key':private}})
        cert = base64.b64encode(pem.encode()).decode()
    apply(NEXUS,{'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'osa-ingress-ca','namespace':'osa'},'data':{'ca.crt':base64.b64decode(cert).decode()}})
    template = (ROOT/'deploy/nginx-osa-ingress.conf.template').read_text(encoding='utf-8')
    apply(NEXUS,{'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'osa-ingress-nginx','namespace':'osa'},'data':{'default.conf.template':template,'nginx-completion.py':(ROOT/'deploy/nginx-completion.py').read_text(encoding='utf-8'),'nginx.conf':'worker_processes 4;\nerror_log /dev/stderr notice;\nevents { worker_connections 4096; }\nhttp { include /etc/nginx/mime.types; sendfile on; keepalive_timeout 65; include /etc/nginx/conf.d/*.conf; }\n'}})
    conf = json.loads(kubectl(OSA,'get','configmap','cross-osa-nginx','-o','json'))
    if 'location = /internal/ingress' not in conf['data']['default.conf']:
        conf['data']['default.conf'] = conf['data']['default.conf'].replace('    location / {','''    location = /internal/ingress {
        proxy_pass http://osa-admin.osa.svc.cluster.local:8081/api/downloads;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_connect_timeout 5s;
        proxy_read_timeout 15s;
    }
    location / {''',1)
        kubectl(OSA,'patch','configmap','cross-osa-nginx','--type','merge','--patch',json.dumps({'data':conf['data']}))
    apply(NEXUS,{'apiVersion':'v1','kind':'PersistentVolumeClaim','metadata':{'name':'osa-ingress-completions','namespace':'osa'},'spec':{'accessModes':['ReadWriteOnce'],'resources':{'requests':{'storage':'1Gi'}}}})
    transport = json.loads(kubectl(OSA,'get','configmap','cross-osa-nginx','-o','json'))
    value = transport['data']['default.conf']
    value = re.sub(r'server_name\s+[^;]+;',f'server_name {address};',value)
    value = re.sub(r'(?m)^\s*allow\s+[^;]+;',f'    allow {nexus_address}/32;',value)
    if 'upstream osa_admin_keepalive' not in value:
        value = 'upstream osa_admin_keepalive { server osa-admin.osa.svc.cluster.local:8081; keepalive 128; }\nupstream osa_artifacts_keepalive { server osa-proxy.osa.svc.cluster.local:8080; keepalive 128; }\n'+value
    value = value.replace('http://osa-admin.osa.svc.cluster.local:8081/','http://osa_admin_keepalive/').replace('http://osa-proxy.osa.svc.cluster.local:8080;','http://osa_artifacts_keepalive;')
    transport['data']['default.conf'] = value
    transport['data']['nginx.conf'] = 'worker_processes 4;\nerror_log /dev/stderr notice;\nevents { worker_connections 4096; }\nhttp { include /etc/nginx/mime.types; sendfile on; keepalive_timeout 65; include /etc/nginx/conf.d/*.conf; }\n'
    kubectl(OSA,'patch','configmap','cross-osa-nginx','--type','merge','--patch',json.dumps({'data':transport['data']}))
    gateway = json.loads(kubectl(OSA,'get','deploy','cross-osa-nginx','-o','json'))
    nginx_name = gateway['spec']['template']['spec']['containers'][0]['name']
    mounts = [{'mountPath':'/etc/nginx/conf.d','$patch':'delete'},
              {'name':'nginx-conf','mountPath':'/etc/nginx/conf.d/default.conf','subPath':'default.conf'},
              {'name':'nginx-conf','mountPath':'/etc/nginx/nginx.conf','subPath':'nginx.conf'}]
    kubectl(OSA,'patch','deploy','cross-osa-nginx','--type','strategic','--patch',json.dumps({'spec':{'template':{'spec':{'containers':[{'name':nginx_name,'volumeMounts':mounts}]}}}}))
    complete_conf = json.loads(kubectl(OSA,'get','configmap','cross-osa-nginx','-o','json'))
    if 'location = /internal/complete' not in complete_conf['data']['default.conf']:
        complete_conf['data']['default.conf'] = complete_conf['data']['default.conf'].replace('    location / {', '    location = /internal/complete {\n        proxy_pass http://osa_admin_keepalive/api/downloads/complete;\n        proxy_http_version 1.1;\n        proxy_set_header Connection "";\n    }\n    location / {',1)
        kubectl(OSA,'patch','configmap','cross-osa-nginx','--type','merge','--patch',json.dumps({'data':complete_conf['data']}))
    settings_conf = json.loads(kubectl(OSA,'get','configmap','cross-osa-nginx','-o','json'))
    if 'location = /internal/ingress-settings' not in settings_conf['data']['default.conf']:
        settings_conf['data']['default.conf'] = settings_conf['data']['default.conf'].replace('    location / {', '    location = /internal/ingress-settings {\n        proxy_pass http://osa_admin_keepalive/api/downloads/settings;\n        proxy_http_version 1.1;\n        proxy_set_header Connection "";\n    }\n    location / {',1)
        kubectl(OSA,'patch','configmap','cross-osa-nginx','--type','merge','--patch',json.dumps({'data':settings_conf['data']}))
    env = [{'name':key,'value':value} for key,value in {
        'NEXUS_HOST':'benchmark-nexus.osa.svc.cluster.local',
        'NEXUS_DOCKER_HOST':'cross-docker-upstream.osa.svc.cluster.local',
        'OSA_INGRESS_HOST':f'{address}:32443',
        'OSA_TLS_NAME':address}.items()]
    env += [{'name':'OSA_INGRESS_TOKEN','valueFrom':{'secretKeyRef':{'name':'osa-ingress-secret','key':'token'}}}]
    apply(NEXUS,{'apiVersion':'apps/v1','kind':'Deployment','metadata':{'name':'osa-ingress-nginx','namespace':'osa'},'spec':{
        'replicas':1,'selector':{'matchLabels':{'app':'osa-ingress-nginx'}},'template':{'metadata':{'labels':{'app':'osa-ingress-nginx'}},'spec':{
            'automountServiceAccountToken':False,'securityContext':{'fsGroup':10001},'initContainers':[{'name':'init-completions','image':IMAGE,'securityContext':{'runAsUser':0},'command':['python','-c',"import os; os.chown('/var/lib/osa-ingress',101,10001); os.chmod('/var/lib/osa-ingress',0o2775)"],'volumeMounts':[{'name':'completions','mountPath':'/var/lib/osa-ingress'}]}],'containers':[{'name':'nginx','image':'nginx:1.28-alpine','env':env,
            'ports':[{'containerPort':80},{'containerPort':5501}],
            'resources':{'requests':{'cpu':'100m','memory':'64Mi'},'limits':{'memory':'512Mi'}},
            'volumeMounts':[{'name':'completions','mountPath':'/var/lib/osa-ingress'},{'name':'template','mountPath':'/etc/nginx/nginx.conf','subPath':'nginx.conf','readOnly':True},{'name':'template','mountPath':'/etc/nginx/templates','readOnly':True},{'name':'ca','mountPath':'/etc/nginx/osa-ca','readOnly':True}]},{'name':'completion-delivery','image':IMAGE,'command':['python','/test/nginx-completion.py'],'env':[{'name':'OSA_COMPLETION_URL','value':f'https://{address}:32443/internal/complete'},{'name':'OSA_INGRESS_TOKEN','valueFrom':{'secretKeyRef':{'name':'osa-ingress-secret','key':'token'}}}], 'resources':{'requests':{'cpu':'10m','memory':'32Mi'},'limits':{'memory':'128Mi'}},'volumeMounts':[{'name':'completions','mountPath':'/var/lib/osa-ingress'},{'name':'template','mountPath':'/test','readOnly':True},{'name':'ca','mountPath':'/etc/nginx/osa-ca','readOnly':True}]}],
            'volumes':[{'name':'completions','persistentVolumeClaim':{'claimName':'osa-ingress-completions'}},{'name':'template','configMap':{'name':'osa-ingress-nginx'}},{'name':'ca','configMap':{'name':'osa-ingress-ca'}}]}}}})
    apply(NEXUS,{'apiVersion':'v1','kind':'Service','metadata':{'name':'osa-ingress-nginx','namespace':'osa'},'spec':{
        'type':'NodePort','externalTrafficPolicy':'Local','selector':{'app':'osa-ingress-nginx'},'ports':[{'name':'packages','port':80,'targetPort':80,'nodePort':31550},{'name':'docker','port':5501,'targetPort':5501,'nodePort':31551}]}})
    patch = {'spec':{'template':{'spec':{'containers':[{'name':'proxy','env':[
        {'name':'OSA_INGRESS_TOKEN','valueFrom':{'secretKeyRef':{'name':'osa-ingress-secret','key':'token'}}},
        {'name':'NPM_PROXY_URL','value':f'https://{address}:32443/npm'}]}]}}}}
    kubectl(OSA,'patch','deployment','osa-proxy','--type','strategic','--patch',json.dumps(patch))
    for name in ('osa-proxy','osa-maven-worker','osa-image-worker','osa-trivy-updater'):
        kubectl(OSA,'set','image',f'deploy/{name}','*='+IMAGE)
        if bindings_checksum:
            kubectl(OSA,'patch','deployment',name,'--type','merge','--patch',json.dumps({'spec':{'template':{'metadata':{'annotations':{'osa.test/composer-bindings-sha256':bindings_checksum}}}}}))
    # Enable new registration routes only after the API and package consumers support them.
    for name in ('osa-proxy','osa-maven-worker','osa-image-worker','osa-trivy-updater'):
        print(kubectl(OSA,'rollout','status','deploy/'+name,'--timeout=60s').strip())
    for config,name in ((OSA,'cross-osa-nginx'),(NEXUS,'osa-ingress-nginx')):
        kubectl(config,'rollout','restart','deployment/'+name)
        print(kubectl(config,'rollout','status','deploy/'+name,'--timeout=60s').strip())
    print('PASS isolated ingress deployed; dedicated token and TLS verification enabled')


if __name__ == '__main__':
    main()
