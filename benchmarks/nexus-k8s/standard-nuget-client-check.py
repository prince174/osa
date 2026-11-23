"""Isolated pinned SDK restore -> test Nexus, nupkg SHA-256 and PostgreSQL UUID."""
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
manifest=json.loads((root/'ingress-runs/functional/dotnet-client-manifest.json').read_text())
image='mcr.microsoft.com/dotnet/sdk@'+manifest['digest']
name='osa-nuget-sdk-check'
with tempfile.TemporaryDirectory(prefix='osa-nuget-project-') as directory:
    project=Path(directory)
    (project/'Test.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><NuGetAudit>false</NuGetAudit></PropertyGroup><ItemGroup><PackageReference Include="Newtonsoft.Json" Version="12.0.1" /></ItemGroup></Project>',encoding='utf-8')
    (project/'NuGet.Config').write_text('<configuration><packageSources><clear/><add key="test-nexus" value="http://127.0.0.1:31550/repository/osa-cross-nuget/index.json" protocolVersion="3" allowInsecureConnections="true"/></packageSources></configuration>',encoding='utf-8')
    command=['docker','create','--name',name,'--label','osa.test=nuget-sdk','--cpus','1','--memory','768m',
             '--network','container:osa-nexus-e2e-control-plane','--mount','type=bind,source='+directory+',target=/test,readonly',
             '-e','DOTNET_CLI_HOME=/tmp/dotnet-home','-e','DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1','-e','DOTNET_CLI_TELEMETRY_OPTOUT=1',
             '-e','DOTNET_NOLOGO=1','-e','NUGET_HTTP_CACHE_PATH=/tmp/nuget-http','-e','NUGET_CERT_REVOCATION_MODE=offline',
             image,'dotnet','restore','/test/Test.csproj','--configfile','/test/NuGet.Config','--packages','/tmp/packages',
             '-p:BaseIntermediateOutputPath=/tmp/obj/','-p:MSBuildProjectExtensionsPath=/tmp/obj/','--disable-parallel','--verbosity','minimal']
    subprocess.run(command,check=True,capture_output=True,text=True,timeout=180)
    try:
        r=subprocess.run(['docker','start','--attach',name],capture_output=True,text=True,timeout=240)
        state=json.loads(subprocess.check_output(['docker','inspect',name],text=True))[0]['State']
        assert r.returncode==0 and state['ExitCode']==0,'SDK restore failed: '+r.stdout[-1000:]+r.stderr[-1000:]
        target=project/'newtonsoft.json.12.0.1.nupkg'
        subprocess.run(['docker','cp',name+':/tmp/packages/newtonsoft.json/12.0.1/newtonsoft.json.12.0.1.nupkg',str(target)],check=True,capture_output=True,text=True)
        checksum=hashlib.sha256(target.read_bytes()).hexdigest()
        expected=json.loads((root/'ingress-runs/nuget-20261120-a/package-evidence.json').read_text())['receipts'][0]['sha256']
        assert checksum==expected
        output=r.stdout
    finally:
        # Only this helper's newly created, labelled disposable container.
        subprocess.run(['docker','rm','--force',name],check=True,capture_output=True)
source='START='+repr(start)+'''\nimport asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(60):
   rows=await db.fetch("""SELECT a.id::text,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
    FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
    JOIN scans s ON s.id=e.scan_id WHERE a.date>=$1::text::timestamptz AND a.repository='osa-cross-nuget' AND a.subject='newtonsoft.json'""",START)
   if len(rows)==1 and rows[0]['phase']=='done':break
   await asyncio.sleep(1)
  assert len(rows)==1 and rows[0]['success'] and rows[0]['resolved'] and rows[0]['state']=='done' and rows[0]['version']=='12.0.1'
  print(json.dumps([dict(row) for row in rows]))
 finally:await db.close()
asyncio.run(main())'''
rows=inside(source)
evidence={'pass':True,'image':image,'sdk_restore':True,'sha256':checksum,'database_rows':rows,'stdout':output,
          'scope':'Temporary project/cache; restore only, no build/run; SDK audit disabled in test project; OSA OSV analysis enabled'}
(root/'ingress-runs/nuget-20261120-a/standard-dotnet-client.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'scan_id':rows[0]['scan_id'],'nupkg_events':len(rows),'sha256':checksum}))
