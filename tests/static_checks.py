"""Portable source/UI/config sanity checks; no services are mutated."""
from pathlib import Path
import ast,subprocess,re,os,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[1];count=0
for path in root.rglob('*.py'):
 if any(part in ('.git','__pycache__','.venv') for part in path.parts):continue
 ast.parse(path.read_text(encoding='utf-8-sig'));count+=1
for path in (root/'docs').glob('*.drawio'):ET.parse(path)
for path in [root/'index.html',root/'docs/osa-pilots.html']:
 for script in re.findall(r'<script[^>]*>(.*?)</script>',path.read_text(encoding='utf-8'),re.S):
  result=subprocess.run(['node','--check'],input=script,text=True,encoding='utf-8',capture_output=True)
  assert result.returncode==0,(str(path),result.stderr)
fixture_env={**os.environ,'OSA_ADMIN_TOKEN':'test-only-static-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx','OSA_INGRESS_TOKEN':'test-only-static-ingress-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'}
subprocess.run(['docker','compose','config','--quiet'],cwd=root,env=fixture_env,check=True)
print('PASS',count,'Python files, drawio XML, UI JavaScript, compose config')
