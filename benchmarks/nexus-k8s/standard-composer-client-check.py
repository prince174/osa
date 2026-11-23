"""Pinned Composer downloads one approved dist through Nexus; no library code executed."""
import argparse,base64,json,os,re,subprocess
from pathlib import Path

parser=argparse.ArgumentParser();parser.add_argument('--run',default='composer-dist-20261120-a');parser.add_argument('--version',default='4.4.0');parser.add_argument('--repository',action='store_true')
parser.add_argument('--metadata',type=Path);parser.add_argument('--expected-run',action='append',default=[]);parser.add_argument('--require-virtual',action='append',default=[]);args=parser.parse_args()
assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',args.version)
assert all(re.fullmatch(r'[A-Za-z0-9-]{1,44}',run) for run in args.expected_run)
root=Path(__file__).resolve().parent;directory=root/'ingress-runs'/args.run
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pod=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items'] if not p['metadata'].get('deletionTimestamp'))
def inside(source):
    r=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,capture_output=True,text=True,timeout=150)
    assert r.returncode==0,'Read-only PostgreSQL acceptance failed: '+r.stdout[-1000:]
    return json.loads(r.stdout)
start=inside('''import asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL']);print(json.dumps(await db.fetchval('SELECT clock_timestamp()::text')));await db.close()
asyncio.run(main())''')
binding=next(b for b in json.loads((directory/'approved-bindings.json').read_text()) if b['version']==args.version)
metadata_file=args.metadata or directory/'metadata-snapshot.json'
metadata=json.loads(metadata_file.read_text()) if metadata_file.exists() else json.loads((directory/'approved-bindings.provenance.json').read_text())['selected_metadata']
metadata=metadata.get('selected_metadata',metadata)
metadata={'name':binding['package'],**metadata}
assert metadata['name']==binding['package'] and metadata['version'].removeprefix('v')==binding['version']
fixtures=[json.loads((root/'ingress-runs'/run/'package-evidence.json').read_text()) for run in [args.run]+args.expected_run]
expected_coordinates={f['subject']:f['version'] for f in fixtures}
expected_hashes={f['subject']:f['receipts'][0]['sha256'] for f in fixtures}
package=dict(metadata);package['dist']={**metadata['dist'],'url':'http://127.0.0.1:31550/repository/osa-cross-composer/'+binding['path']}
project={'name':'osa/composer-acceptance','require':{binding['package']:binding['version']},
    'repositories':[{'type':'package','package':package},{'packagist.org':False}],
    'config':{'secure-http':False,'allow-plugins':False}}
virtual_requirements={}
for item in args.require_virtual:
    match=re.fullmatch(r'([a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*)=([0-9]+\.[0-9]+\.[0-9]+)',item)
    assert match,'Explicit virtual-package name=version required'
    name,version=match.groups();assert name not in project['require']
    virtual_requirements[name]=version;project['require'][name]=version
if args.repository:
    index_receipt=json.loads((directory/'package-evidence.json').read_text())['index_receipt']
    url=index_receipt['url']
    assert re.fullmatch(r'http://127\.0\.0\.1:31550/repository/osa-composer-index-pilot/(?:[a-f0-9]{64}/)?packages\.json',url)
    project['repositories']=[{'type':'composer','url':url.removesuffix('packages.json')},{'packagist.org':False}]
encoded=base64.b64encode(json.dumps(project).encode()).decode()
script="""set -eu
mkdir -p /tmp/osa-composer/project
cd /tmp/osa-composer/project
printf '%s' '"""+encoded+"""' | base64 -d > composer.json
composer --version >&2
composer update --no-audit --no-scripts --no-plugins --no-autoloader --ignore-platform-reqs --prefer-dist --no-interaction --no-progress >&2
php -r '$files=glob("/tmp/osa-composer/cache/files/*/*/*.zip");$archives=[];foreach($files as $f){$parts=explode("/",substr($f,strlen("/tmp/osa-composer/cache/files/")));$archives[$parts[0]."/".$parts[1]]=hash_file("sha256",$f);}echo json_encode(["lock"=>json_decode(file_get_contents("composer.lock"),true),"archives"=>$archives,"archive_count"=>count($files),"archive_sha256"=>count($files)==1?hash_file("sha256",$files[0]):null]);'
"""
image='composer@sha256:ec31187cf6de8fbb71d2c493ec704f5b76955a3090b3295adf39f0fd5d1eb479'
command=['docker','run','--rm','-i','--name','osa-composer-'+args.run,'--label','osa.test=composer-standard','--cpus','1','--memory','768m',
    '--network','container:osa-nexus-e2e-control-plane','-e','COMPOSER_HOME=/tmp/osa-composer/home','-e','COMPOSER_CACHE_DIR=/tmp/osa-composer/cache',
    '-e','COMPOSER_ALLOW_SUPERUSER=1','--entrypoint','sh',image,'-s']
r=subprocess.run(command,input=script.encode(),capture_output=True,timeout=300);stderr=r.stderr.decode();(directory/'composer-client.log').write_text(stderr,encoding='utf-8')
assert r.returncode==0,'Standard Composer failed: '+stderr[-2000:]
receipt=json.loads(r.stdout);expected=expected_hashes[binding['package']]
assert receipt['archive_count']==len(expected_coordinates) and receipt['archives']==expected_hashes
packages=receipt['lock']['packages'];assert {p['name']:p['version'].removeprefix('v') for p in packages}==expected_coordinates
for name,version in virtual_requirements.items():
    assert name not in expected_coordinates and any(p.get('provide',{}).get(name)==version for p in packages)
catalog=json.loads((directory/'approved-bindings.json').read_text())
for package in packages:
 approved=next(b for b in catalog if b['package']==package['name'] and b['version']==package['version'].removeprefix('v'))
 assert package['dist']['reference']==approved['path'].split('/')[-1]
source='START='+repr(start)+'\nEXPECT='+repr(expected_coordinates)+'''\nimport asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(90):
   rows=await db.fetch("""SELECT a.id::text,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
    FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
    JOIN scans s ON s.id=e.scan_id WHERE a.date>=$1::text::timestamptz AND a.repository='osa-cross-composer'
    AND a.kind='composer' AND a.subject=ANY($2::text[])
    AND a.uri NOT LIKE '%osa_run=%'""",START,list(EXPECT))
   if len(rows)==len(EXPECT) and all(r['phase']=='done' for r in rows):break
   await asyncio.sleep(1)
  assert len(rows)==len(EXPECT) and all(r['resolved'] and r['success'] and r['state']=='done' for r in rows)
  assert {r['subject']:r['version'] for r in rows}==EXPECT
  print(json.dumps([dict(r) for r in rows]))
 finally:await db.close()
asyncio.run(main())'''
rows=inside(source)
evidence={'pass':True,'standard_composer_client':True,'repository_type':'composer' if args.repository else 'package','project':project,'image':image,'receipt':receipt,'database_rows':rows,'stderr':stderr,
    'scope':'One approved package metadata snapshot, Packagist disabled, temporary container project/cache, platform requirements ignored for download-only test, no scripts/plugins/autoload/library execution'}
(directory/'standard-composer-client.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'registered_dist_downloads':len(rows),'sha256':expected,'scan_ids':[r['scan_id'] for r in rows]}))
