"""Disposable resource-limited metadata inventory of the previously accepted WAR.

Fetches the public fixture once. Does not change application DB, images or workers.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

base = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run', required=True)
args = parser.parse_args()
if not re.fullmatch(r'[A-Za-z0-9-]{1,44}', args.run):
    parser.error('run must contain 1-44 letters, digits or hyphens')
output = base/'ingress-runs'/args.run
output.mkdir(exist_ok=False)
tests = subprocess.run(['python', str(base/'jvm-inventory-check.py')], capture_output=True, text=True, check=True)
(output/'hostile-fixtures.json').write_text(tests.stdout, encoding='utf-8')
script = '''import sys,json,hashlib,urllib.request
sys.path.insert(0,'/test/prototypes')
from jvm_archive_inventory import inventory,Limits
url='https://repo.maven.apache.org/maven2/org/apache/wicket/wicket-examples/9.18.0/wicket-examples-9.18.0.war'
with urllib.request.urlopen(url,timeout=45) as response:
 assert response.status==200
 blob=response.read(Limits().archive_bytes+1)
assert len(blob)<=Limits().archive_bytes
sha=hashlib.sha256(blob).hexdigest()
assert sha=='74c3a02ad451a600844278b46f48a726feb7980b8dbdb6bb64724f0fdb41bf35'
result=inventory(blob,'wicket-examples-9.18.0.war')
assert result['components'] and result['counters']['archives']==78
assert not result['issues'],result['issues']
assert any(row['purl']=='pkg:maven/org.apache.wicket/wicket-core@9.18.0' for row in result['components'])
print(json.dumps({'pass':True,'public_url':url,'sha256':sha,'bytes':len(blob),'result':result}))
'''
completed = subprocess.run(['docker','run','--rm','-i','--cpus','1','--memory','512m',
    '--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
    '-v',str(base)+':/test:ro','--entrypoint','python','osa-proxy:ingress-digest-v32','-'],
    input=script,text=True,capture_output=True,timeout=180)
(output/'stderr.txt').write_text(completed.stderr,encoding='utf-8')
if completed.returncode:
    raise SystemExit(completed.stderr)
result=json.loads(completed.stdout)
(output/'inventory.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'pass':result['pass'],'components':len(result['result']['components']),
                  'without_metadata':len(result['result']['archives_without_coordinates']),
                  'status':result['result']['status'],'evidence':str(output)}))
