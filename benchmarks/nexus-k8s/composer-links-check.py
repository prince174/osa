"""Offline real-Composer solver tests; synthetic packages never enter Nexus or PostgreSQL."""
import copy,hashlib,importlib.util,json,subprocess
from pathlib import Path
from composer_catalog import dependency_links

base=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('builder',base/'build-composer-index.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
directory=base/'ingress-runs/composer-links-20261121-a';fixtures=directory/'fixtures';fixtures.mkdir(parents=True,exist_ok=True)

def release(name,version='1.0.0',**links):
    ref=hashlib.sha1((name+'@'+version).encode()).hexdigest() # Synthetic reference, never downloaded.
    return {'name':'osa-fixture/'+name,'version':version,
        'dist':{'type':'zip','url':'https://api.github.com/repos/osa-fixture/'+name+'/zipball/'+ref,'reference':ref},**links}

cases={
 'provide':([release('root',require={'osa-fixture/virtual':'^1.0'}),release('provider',provide={'osa-fixture/virtual':'1.0.0'})],{'osa-fixture/root':'1.0.0','osa-fixture/provider':'1.0.0'}),
 'replace':([release('root',require={'osa-fixture/original':'^1.0'}),release('replacer',replace={'osa-fixture/original':'self.version'})],{'osa-fixture/root':'1.0.0','osa-fixture/replacer':'1.0.0'}),
 'conflict':([release('root',require={'osa-fixture/dep':'^1.0 || ^2.0'},conflict={'osa-fixture/dep':'<2.0'}),release('dep'),release('dep','2.0.0')],{'osa-fixture/root':'1.0.0','osa-fixture/dep':'1.0.0'})}
cases['control']=(copy.deepcopy(cases['conflict'][0]),dict(cases['conflict'][1]));cases['control'][0][0].pop('conflict')
for name,(snapshots,requires) in cases.items():
    bindings=[]
    for snapshot in snapshots:
        binding,_=builder.metadata_import.binding_from_metadata({'package':{'name':snapshot['name'],'versions':{'release':snapshot}}},snapshot['name'],snapshot['version'])
        bindings.append(binding)
        assert dependency_links(builder.metadata_import.release_snapshot(snapshot))==dependency_links(snapshot)
    index=builder.build_index(bindings,snapshots,'https://nexus.test/repository/dist/')
    folder=fixtures/name;folder.mkdir(exist_ok=True)
    (folder/'packages.json').write_text(json.dumps(index),encoding='utf-8')
    project={'name':'osa/solver-acceptance','require':requires,'repositories':[{'type':'composer','url':'http://127.0.0.1:18080/'+name+'/'},{'packagist.org':False}],'config':{'secure-http':False,'allow-plugins':False}}
    (folder/'project.json').write_text(json.dumps(project),encoding='utf-8')
negative=0
for field in ('require','conflict','provide','replace'):
    for bad in ([],None,{'osa-fixture/test':True},{'bad\nkey':'*'},{'osa-fixture/test':''},{'osa-fixture/test':'x'*1025},{'pkg'+str(i):'*' for i in range(2001)}):
        try:dependency_links({field:bad})
        except ValueError:negative+=1
        else:raise AssertionError('Invalid dependency map accepted')

image='composer@sha256:ec31187cf6de8fbb71d2c493ec704f5b76955a3090b3295adf39f0fd5d1eb479'
preexisting=subprocess.run(['docker','image','inspect',image],capture_output=True).returncode==0
script=r'''set -eu
php -S 127.0.0.1:18080 -t /fixtures >/tmp/http.log 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT
sleep 1
for scenario in provide replace conflict control; do
 mkdir -p /tmp/solver/$scenario
 cd /tmp/solver/$scenario
 cp /fixtures/$scenario/project.json composer.json
 set +e
 composer update --no-install --no-audit --no-scripts --no-plugins --no-interaction --no-progress --ignore-platform-reqs >output.log 2>&1
 result_code=$?
 set -e
 printf '%s' "$result_code" >exitcode
done
php -r '$out=[];foreach(["provide","replace","conflict","control"] as $name){$p="/tmp/solver/$name/";$out[$name]=["code"=>(int)file_get_contents($p."exitcode"),"log"=>file_get_contents($p."output.log"),"lock"=>file_exists($p."composer.lock")?json_decode(file_get_contents($p."composer.lock"),true):null];}echo json_encode($out);'
'''
result=subprocess.run(['docker','run','--rm','-i','--name','osa-composer-links-offline','--label','osa.test=composer-links','--network','none','--cpus','1','--memory','512m',
    '--mount','type=bind,source='+str(fixtures)+',target=/fixtures,readonly','-e','COMPOSER_HOME=/tmp/composer-home','-e','COMPOSER_CACHE_DIR=/tmp/composer-cache',
    '-e','COMPOSER_ALLOW_SUPERUSER=1','--entrypoint','sh',image,'-s'],input=script.encode(),capture_output=True,timeout=180)
(directory/'client-stderr.log').write_bytes(result.stderr)
assert result.returncode==0,result.stderr.decode()[-1000:]
proof=json.loads(result.stdout)
assert {k:v['code'] for k,v in proof.items()}=={'provide':0,'replace':0,'conflict':2,'control':0},proof
for name in ('provide','replace','control'):
    selected={p['name']:p['version'] for p in proof[name]['lock']['packages']}
    assert selected==cases[name][1],(name,selected)
assert 'conflict' in proof['conflict']['log'].lower()
summary={'pass':True,'network':'none','synthetic_metadata_only':True,'archive_downloads':0,'no_nexus_or_database_writes':True,
    'invalid_dependency_maps_rejected':negative,'cases':proof,'image':image,'image_preexisting':preexisting}
(directory/'result.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
if not preexisting:subprocess.run(['docker','image','rm',image],check=True,capture_output=True)
print(json.dumps({k:summary[k] for k in ('pass','network','synthetic_metadata_only','archive_downloads','invalid_dependency_maps_rejected')}))
