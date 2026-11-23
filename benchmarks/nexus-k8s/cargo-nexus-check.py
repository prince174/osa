"""Cargo raw fallback through only named test Nexus; verify sparse checksum, manifest, PG/API."""
import argparse,asyncio,hashlib,json,os,re,subprocess,sys,time,uuid,tarfile,gzip,io
from pathlib import Path

async def inside(args):
    import aiohttp,asyncpg
    repository='osa-cross-cargo';base='http://'+CONFIG['address']+':31550'
    api=base+'/service/rest/v1';module='time';version='0.1.44';created=[]
    async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('admin',CONFIG['password'])) as admin:
        for repo,remote in [('osa-cross-cargo-index','https://index.crates.io'),(repository,'https://static.crates.io/crates')]:
            async with admin.get(api+'/repositories/raw/proxy/'+repo,allow_redirects=False) as response:
                status=response.status;current=await response.json() if status==200 else None
            if status==404:
                body={'name':repo,'online':True,'storage':{'blobStoreName':'default','strictContentTypeValidation':True},
                      'proxy':{'remoteUrl':remote,'contentMaxAge':1440,'metadataMaxAge':5},
                      'negativeCache':{'enabled':False,'timeToLive':60},
                      'httpClient':{'blocked':False,'autoBlock':False,'connection':{'retries':0,'timeout':60}}}
                async with admin.post(api+'/repositories/raw/proxy',json=body,allow_redirects=False) as response:
                    assert response.status==201,('Cargo raw repository create failed',response.status)
                created.append(repo)
            else:assert status==200 and current['proxy']['remoteUrl'].rstrip('/')==remote,'Existing repository differs; not overwritten'
    db=await asyncpg.connect(os.environ['DATABASE_URL'])
    try:
        receipts=[]
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as client:
            relative=module+'/'+module+'-'+version+'.crate'
            async with client.get(base+'/repository/osa-cross-cargo-index/config.json') as response:
                assert response.status==200;config=await response.json()
            assert config['dl']==base+'/repository/osa-cross-cargo/{crate}/{crate}-{version}.crate' and config['auth-required'] is False
            async with client.get(base+'/repository/osa-cross-cargo-index/ti/me/time') as response:
                assert response.status==200;index=await response.text()
            metadata=next(json.loads(line) for line in index.splitlines() if json.loads(line)['vers']==version)
            assert metadata['name']==module and not metadata['yanked']
            async with client.get('https://index.crates.io/ti/me/time') as response:
                assert response.status==200;public_index=await response.text()
            assert next(json.loads(line)['cksum'] for line in public_index.splitlines() if json.loads(line)['vers']==version)==metadata['cksum']
            async with client.get('https://static.crates.io/crates/'+relative) as response:
                assert response.status==200;public=await response.read()
            expected=hashlib.sha256(public).hexdigest()
            assert expected==metadata['cksum']=='6db9e6914ab8b1ae1c260a4ae7a49b6c5611b40328a735b21862567685e73255'
            import tomllib
            with tarfile.open(fileobj=io.BytesIO(public),mode='r:gz') as archive:
                member=archive.extractfile('time-0.1.44/Cargo.toml');assert member
                info=tomllib.loads(member.read().decode())
                assert info['package']['name']==module and info['package']['version']==version
            for seq in range(2):
                url=base+'/repository/'+repository+'/'+relative+'?osa_run='+args.run+'&osa_attempt='+str(seq)
                async with client.get(url,allow_redirects=False) as response:
                    body=await response.read();assert response.status==200,('Cargo download status',response.status)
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
        assert len(rows)==2 and all(r['resolved'] and r['success'] and r['kind']=='cargo' and r['subject']==module and r['version']==version for r in rows)
        scan_id=rows[0]['scan_id']
        async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
            async with client.get('http://127.0.0.1:8081/api/reports/'+str(scan_id)) as response:
                assert response.status==200;report=await response.json()
        assert report['state']=='done' and report['findings'] and report['inventory'][0]['purl']=='pkg:cargo/time@0.1.44'
        cache=await db.fetchrow("SELECT expires_at>now() AS fresh,jsonb_array_length(advisories) AS advisories FROM osv_cache WHERE ecosystem='crates.io' AND package=$1 AND version=$2",module,version)
        assert cache and cache['fresh'] and cache['advisories']>0
        print(json.dumps({'pass':True,'kind':'cargo','subject':module,'version':version,'repository':repository,'repositories_created':created,'scan_id':scan_id,'findings':len(report['findings']),
                          'inventory_count':len(report['inventory']),'ecosystem_packages':report['inventory'],'purl_type':'cargo',
                          'registrations':len(rows),'receipts':receipts,'osv_cache':dict(cache),'standard_cargo_client':False,
                          'protocol':'Cargo sparse index + two Nexus raw proxies; SHA-256 equals index and public CDN; no crate code executed'},default=str))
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
    assert result.returncode==0,'Cargo acceptance failed: '+result.stdout.strip()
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
