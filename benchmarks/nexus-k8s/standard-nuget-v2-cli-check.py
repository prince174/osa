"""Signed Microsoft NuGet CLI -> test Nexus, nupkg SHA-256 and PostgreSQL UUID."""
import hashlib,json,os,subprocess,tempfile
from pathlib import Path

root=Path(__file__).resolve().parent
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pod=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items'] if not p['metadata'].get('deletionTimestamp'))
def inside(source):
    r=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,capture_output=True,text=True,timeout=120)
    assert r.returncode==0,'Read-only PostgreSQL acceptance failed'
    return json.loads(r.stdout)
start=inside('''import asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL']);print(json.dumps(await db.fetchval('SELECT clock_timestamp()::text')));await db.close()
asyncio.run(main())''')
tool=Path(os.environ['TEMP'])/'osa-nuget-cli-v22/nuget.exe'
assert tool.is_file()
signature_script="$s=Get-AuthenticodeSignature -LiteralPath (Join-Path $env:TEMP 'osa-nuget-cli-v22\\nuget.exe'); @{Status=$s.Status.ToString();Publisher=$s.SignerCertificate.Subject;Thumbprint=$s.SignerCertificate.Thumbprint} | ConvertTo-Json"
signature=json.loads(subprocess.check_output(['pwsh.exe','-NoProfile','-NonInteractive','-Command',signature_script],text=True))
assert signature['Status']=='Valid' and 'CN=Microsoft Corporation,' in signature['Publisher'], 'Only a valid Microsoft-signed CLI may run'
tool_hash=hashlib.sha256(tool.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='osa-nuget-cli-test-') as directory:
    project=Path(directory)
    assert project.resolve().parent==Path(tempfile.gettempdir()).resolve()
    config=project/'NuGet.Config'
    config.write_text('<configuration><packageSources><clear/><add key="test-nexus" value="http://127.0.0.1:18596/repository/osa-cross-nuget-v2" protocolVersion="2" allowInsecureConnections="true"/></packageSources></configuration>',encoding='utf-8')
    env=dict(os.environ)
    env.update(NUGET_PACKAGES=str(project/'global-packages'),NUGET_HTTP_CACHE_PATH=str(project/'http-cache'),NUGET_SCRATCH=str(project/'scratch'),NUGET_PLUGINS_CACHE_PATH=str(project/'plugins-cache'),NUGET_CERT_REVOCATION_MODE='offline')
    command=[str(tool),'install','Newtonsoft.Json','-Version','12.0.1','-ConfigFile',str(config),'-OutputDirectory',str(project/'packages'),
             '-DependencyVersion','Ignore','-DirectDownload','-NoHttpCache','-NonInteractive','-PackageSaveMode','nupkg','-ForceEnglishOutput']
    r=subprocess.run(command,cwd=project,env=env,capture_output=True,text=True,timeout=180)
    assert r.returncode==0,'NuGet CLI failed: '+r.stdout[-1500:]+r.stderr[-1500:]
    packages=list((project/'packages').rglob('*.nupkg'));assert len(packages)==1
    checksum=hashlib.sha256(packages[0].read_bytes()).hexdigest()
    expected=json.loads((root/'ingress-runs/nuget-v2-20261120-a/package-evidence.json').read_text())['receipts'][0]['sha256']
    assert checksum==expected
    output=r.stdout
source='START='+repr(start)+'''\nimport asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(60):
   rows=await db.fetch("""SELECT a.id::text,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
    FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
    JOIN scans s ON s.id=e.scan_id WHERE a.date>=$1::text::timestamptz AND a.repository='osa-cross-nuget-v2' AND a.subject='newtonsoft.json'""",START)
   if len(rows)==1 and rows[0]['phase']=='done':break
   await asyncio.sleep(1)
  assert len(rows)==1 and rows[0]['success'] and rows[0]['resolved'] and rows[0]['state']=='done' and rows[0]['version']=='12.0.1'
  print(json.dumps([dict(row) for row in rows]))
 finally:await db.close()
asyncio.run(main())'''
rows=inside(source)
evidence={'pass':True,'standard_nuget_cli':True,'signature':signature,'tool_sha256':tool_hash,'source':'https://dist.nuget.org/win-x86-commandline/v6.14.0/nuget.exe',
          'sha256':checksum,'database_rows':rows,'stdout':output,'scope':'Temporary config/output/cache; no project modified, no build/run; dependency resolution disabled for this one-package download'}
(root/'ingress-runs/nuget-v2-20261120-a/standard-nuget-cli.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'scan_id':rows[0]['scan_id'],'nupkg_events':len(rows),'sha256':checksum}))
