"""NuGet V2 .nupkg through only the named test Nexus; compare public bytes and PG/API."""
import argparse,asyncio,hashlib,json,os,re,subprocess,sys,time,uuid,zipfile,io
from pathlib import Path

async def inside(args):
    import aiohttp,asyncpg
    repository='osa-cross-nuget-v2';base='http://'+CONFIG['address']+':31550'
    api=base+'/service/rest/v1';module='newtonsoft.json';version='12.0.1'
    async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('admin',CONFIG['password'])) as admin:
        async with admin.get(api+'/repositories/nuget/proxy/'+repository,allow_redirects=False) as response:
            status=response.status;current=await response.json() if status==200 else None
        if status==404:
            body={'name':repository,'online':True,'storage':{'blobStoreName':'default','strictContentTypeValidation':True},
                  'proxy':{'remoteUrl':'https://www.nuget.org/api/v2','contentMaxAge':1440,'metadataMaxAge':1440},
                  'negativeCache':{'enabled':False,'timeToLive':60},
                  'nugetProxy':{'nugetVersion':'V2','queryCacheItemMaxAge':3600},
                  'httpClient':{'blocked':False,'autoBlock':False,'connection':{'retries':0,'timeout':60}}}
            async with admin.post(api+'/repositories/nuget/proxy',json=body,allow_redirects=False) as response:
                assert response.status==201,('NuGet repository create failed',response.status)
        else:assert status==200 and current['proxy']['remoteUrl'].rstrip('/')=='https://www.nuget.org/api/v2','Existing repository differs; not overwritten'
    db=await asyncpg.connect(os.environ['DATABASE_URL'])
    try:
        receipts=[]
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as client:
            import xml.etree.ElementTree as ET
            metadata_url=base+'/repository/'+repository+"/Packages(Id='Newtonsoft.Json',Version='12.0.1')"
            async with client.get(metadata_url) as response:
                assert response.status==200;metadata=ET.fromstring(await response.read())
            nexus_content=metadata.find('{http://www.w3.org/2005/Atom}content').get('src')
            assert nexus_content.startswith(base+'/repository/'+repository+'/'), 'V2 content bypasses input Nginx'
            filename=module+'.'+version+'.nupkg'
            relative=module+'/'+version+'/'+filename
            public_url='https://api.nuget.org/v3-flatcontainer/'+relative
            async with client.get(public_url) as response:
                assert response.status==200;public=await response.read()
            expected=hashlib.sha256(public).hexdigest()
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(io.BytesIO(public)) as archive:
                nuspec=next(p for p in archive.namelist() if '/' not in p and p.endswith('.nuspec'))
                metadata=ET.fromstring(archive.read(nuspec))
                assert metadata.find('.//{*}metadata/{*}id').text.lower()==module
                assert metadata.find('.//{*}metadata/{*}version').text==version
            for seq in range(2):
                url=nexus_content+'?osa_run='+args.run+'&osa_attempt='+str(seq)
                async with client.get(url,allow_redirects=False) as response:
                    body=await response.read();assert response.status==200,('NuGet download status',response.status)
                    assert hashlib.sha256(body).hexdigest()==expected
                    assert response.headers.get('X-OSA-Registration-Status')=='204'
                    receipts.append({'id':str(uuid.UUID(response.headers['X-OSA-Request-ID'])),'bytes':len(body),'sha256':expected})
        keys=[uuid.UUID(r['id']) for r in receipts];deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            rows=await db.fetch("""SELECT a.id,a.resolved,a.kind,a.subject,a.version,e.phase,e.success,s.state,s.id AS scan_id
                FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id
                JOIN events e ON e.observation_id=c.observation_id JOIN scans s ON s.id=e.scan_id WHERE a.id=ANY($1::uuid[])""",keys)
            if len(rows)==2 and all(r['phase']=='done' and r['state']=='done' for r in rows):break
            await asyncio.sleep(1)
        assert len(rows)==2 and all(r['resolved'] and r['success'] and r['kind']=='nuget' and r['subject']==module and r['version']==version for r in rows)
        scan_id=rows[0]['scan_id']
        async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
            async with client.get('http://127.0.0.1:8081/api/reports/'+str(scan_id)) as response:
                assert response.status==200;report=await response.json()
        assert report['state']=='done' and report['findings'] and report['inventory'][0]['purl']=='pkg:nuget/newtonsoft.json@12.0.1'
        assert any('13.0.1' in f['fixed'] for f in report['findings']), 'NuGet case-insensitive fixed-version matching failed'
        cache=await db.fetchrow("SELECT expires_at>now() AS fresh,jsonb_array_length(advisories) AS advisories FROM osv_cache WHERE ecosystem='NuGet' AND package=$1 AND version=$2",module,version)
        assert cache and cache['fresh'] and cache['advisories']>0
        print(json.dumps({'pass':True,'repository':repository,'protocol_version':'V2','kind':'nuget','subject':module,'version':version,'repository_created':status==404,'scan_id':scan_id,'findings':len(report['findings']),
                          'inventory_count':len(report['inventory']),'ecosystem_packages':report['inventory'],'purl_type':'nuget',
                          'registrations':len(rows),'receipts':receipts,'osv_cache':dict(cache),'standard_dotnet_restore':False,
                          'protocol':'NuGet V2 .nupkg, public SHA-256 comparison; no module code executed'},default=str))
    finally:await db.close()

def host(args):
    base=Path(__file__).resolve().parent
    osa=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
    nexus=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml'),'-n','osa']
    for command,expected in [(osa,'kind-osa-cross'),(nexus,'kind-osa-nexus-e2e')]:assert subprocess.check_output(command+['config','current-context'],text=True).strip()==expected
    address=next(a['address'] for a in json.loads(subprocess.check_output(nexus+['get','node','osa-nexus-e2e-control-plane','-o','json'],text=True))['status']['addresses'] if a['type']=='InternalIP' and ':' not in a['address'])
    pod=json.loads(subprocess.check_output(nexus+['get','pods','-l','app=benchmark-nexus','-o','json'],text=True))['items'][0]['metadata']['name']
    password=subprocess.check_output(nexus+['exec',pod,'--','cat','/nexus-data/admin.password'],text=True).strip()
    proxy=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(osa+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items'] if not p['metadata'].get('deletionTimestamp'))
    source='CONFIG='+repr({'address':address,'password':password})+'\n'+Path(__file__).read_text(encoding='utf-8')
    result=subprocess.run(osa+['exec','-i',proxy,'--','python','-','--inside','--run',args.run],input=source,capture_output=True,text=True,encoding='utf-8',timeout=360)
    assert result.returncode==0,'NuGet acceptance failed: '+result.stdout.strip()
    evidence=json.loads(result.stdout);directory=base/'ingress-runs'/args.run;directory.mkdir(exist_ok=True)
    (directory/'package-evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps({'pass':True,'scan_id':evidence['scan_id'],'registrations':evidence['registrations'],'findings':evidence['findings']}))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--inside',action='store_true');parser.add_argument('--run',required=True)
    args=parser.parse_args();assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run)
    if args.inside:
        try:asyncio.run(inside(args))
        except Exception as error:
            print(json.dumps({'error':type(error).__name__,'detail':str(error) if isinstance(error,AssertionError) else 'Request failed; credentials omitted'}));raise SystemExit(1)
    else:host(args)
