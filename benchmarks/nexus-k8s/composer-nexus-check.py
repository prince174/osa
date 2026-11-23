"""Approved Composer GitHub dist through only test Nexus; compare bytes, authority and PG/API."""
import argparse,asyncio,hashlib,json,os,re,subprocess,sys,time,uuid,tarfile,gzip,io
from pathlib import Path

async def inside(args):
    import aiohttp,asyncpg
    repository='osa-cross-composer';base='http://'+CONFIG['address']+':31550'
    api=base+'/service/rest/v1';module=args.package;version=args.version
    index_receipt=None
    async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('admin',CONFIG['password'])) as admin:
        async with admin.get(api+'/repositories/raw/proxy/'+repository,allow_redirects=False) as response:
            status=response.status;current=await response.json() if status==200 else None
        if status==404:
            body={'name':repository,'online':True,'storage':{'blobStoreName':'default','strictContentTypeValidation':True},
                  'proxy':{'remoteUrl':'https://codeload.github.com','contentMaxAge':1440,'metadataMaxAge':1440},
                  'negativeCache':{'enabled':False,'timeToLive':60},
                  'httpClient':{'blocked':False,'autoBlock':False,'connection':{'retries':0,'timeout':60}}}
            async with admin.post(api+'/repositories/raw/proxy',json=body,allow_redirects=False) as response:
                assert response.status==201,('Composer raw repository create failed',response.status)
        else:assert status==200 and current['proxy']['remoteUrl'].rstrip('/')=='https://codeload.github.com','Existing repository differs; not overwritten'
        if CONFIG.get('index') is not None:
            index_repository='osa-composer-index-pilot'
            async with admin.get(api+'/repositories/raw/hosted/'+index_repository) as response:
                index_status=response.status;existing=await response.json() if index_status==200 else None
            if index_status==404:
                body={'name':index_repository,'online':True,'storage':{'blobStoreName':'default','strictContentTypeValidation':True,'writePolicy':'ALLOW_ONCE'}}
                async with admin.post(api+'/repositories/raw/hosted',json=body) as response:assert response.status==201
            else:assert index_status==200 and existing['storage']['writePolicy']=='ALLOW_ONCE'
            index_bytes=json.dumps(CONFIG['index'],sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
            snapshot_digest=hashlib.sha256(index_bytes).hexdigest() if CONFIG.get('versioned_index') else None
            index_path='/repository/'+index_repository+'/'+(snapshot_digest+'/' if snapshot_digest else '')+'packages.json'
            index_url=base+index_path
            async with admin.get(index_url) as response:
                code=response.status;document=await response.json() if code==200 else None
            if code==404:
                async with admin.put(index_url,data=index_bytes,headers={'Content-Type':'application/json'}) as response:assert response.status in (200,201,204)
            else:assert code==200 and document==CONFIG['index'],'Existing metadata differs; not overwritten'
            async with admin.get(index_url) as response:
                index_bytes=await response.read();assert response.status==200 and json.loads(index_bytes)==CONFIG['index']
                if snapshot_digest:assert hashlib.sha256(index_bytes).hexdigest()==snapshot_digest
                index_receipt={'url':'http://127.0.0.1:31550'+index_path,'content_addressed':bool(snapshot_digest),'snapshot_digest':snapshot_digest,'created':code==404,
                    'id':str(uuid.UUID(response.headers['X-OSA-Request-ID'])),'status':200,'sha256':hashlib.sha256(index_bytes).hexdigest(),
                    'bytes':len(index_bytes),'versions':sum(len(v) for v in CONFIG['index']['packages'].values())}
    db=await asyncpg.connect(os.environ['DATABASE_URL'])
    try:
        receipts=[]
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as client:
            async with client.get('https://packagist.org/packages/'+module+'.json') as response:
                assert response.status==200;versions=(await response.json())['package']['versions']
                matches=[v for v in versions.values() if v.get('version') in (version,'v'+version)]
                assert len(matches)==1;metadata=matches[0]
            assert re.fullmatch('[a-f0-9]{40}',metadata['dist']['reference'])
            dist_match=re.fullmatch(r'https://api\.github\.com/repos/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/zipball/([a-f0-9]{40})',metadata['dist']['url'])
            assert dist_match and dist_match.group(3)==metadata['dist']['reference']
            relative='/'.join(dist_match.groups()[:2])+'/legacy.zip/'+metadata['dist']['reference']
            bindings=json.loads(await db.fetchval("SELECT value FROM settings WHERE key='composer_dist_bindings'"))
            assert bindings[relative]==[module,version], 'Approved binding not persisted in PostgreSQL'
            async with client.get('https://codeload.github.com/'+relative) as response:
                assert response.status==200;public=await response.read()
            expected=hashlib.sha256(public).hexdigest()
            import zipfile
            with zipfile.ZipFile(io.BytesIO(public)) as archive:
                name=next(n for n in archive.namelist() if n.count('/')==1 and n.endswith('/composer.json'))
                info=json.loads(archive.read(name))
                assert info['name']==module and info['require']==metadata['require']
            for seq in range(2):
                url=base+'/repository/'+repository+'/'+relative+'?osa_run='+args.run+'&osa_attempt='+str(seq)
                async with client.get(url,allow_redirects=False) as response:
                    body=await response.read();assert response.status==200,('Composer download status',response.status)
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
        assert len(rows)==2 and all(r['resolved'] and r['success'] and r['kind']=='composer' and r['subject']==module and r['version']==version for r in rows)
        scan_id=rows[0]['scan_id']
        async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
            async with client.get('http://127.0.0.1:8081/api/reports/'+str(scan_id)) as response:
                assert response.status==200;report=await response.json()
        assert report['state']=='done' and report['inventory'][0]['purl']=='pkg:composer/'+module+'@'+version
        if module=='symfony/process':assert report['findings']
        cache=await db.fetchrow("SELECT expires_at>now() AS fresh,jsonb_array_length(advisories) AS advisories FROM osv_cache WHERE ecosystem='Packagist' AND package=$1 AND version=$2",module,version)
        assert cache and cache['fresh'] and cache['advisories']>=0
        if index_receipt:assert not await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',uuid.UUID(index_receipt['id']))
        unknown=None
        if args.unknown:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as client:
                async with client.get('https://packagist.org/packages/symfony/process.json') as response:
                    assert response.status==200;unbound=(await response.json())['package']['versions']['v'+args.unknown_version]
                ref=unbound['dist']['reference'];assert re.fullmatch('[a-f0-9]{40}',ref)
                unknown_path='symfony/process/legacy.zip/'+ref
                assert unknown_path not in bindings and unbound['dist']['url']=='https://api.github.com/repos/symfony/process/zipball/'+ref
                async with client.get('https://codeload.github.com/'+unknown_path) as response:
                    assert response.status==200;public=await response.read()
                public_hash=hashlib.sha256(public).hexdigest()
                async with client.get(base+'/repository/'+repository+'/'+unknown_path+'?osa_run='+args.run+'&osa_attempt=2',allow_redirects=False) as response:
                    data=await response.read();assert response.status==200 and hashlib.sha256(data).hexdigest()==public_hash
                    assert response.headers['X-OSA-Registration-Status']=='204'
                    unknown_id=uuid.UUID(response.headers['X-OSA-Request-ID'])
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                unmapped=await db.fetchrow('SELECT id::text,uri,subject,version,resolved,error FROM download_attempts WHERE id=$1',unknown_id)
                if unmapped and unmapped['error']=='composer_binding_missing':break
                await asyncio.sleep(1)
            assert unmapped and unmapped['error']=='composer_binding_missing' and not unmapped['resolved']
            assert unmapped['subject']==unmapped['version']==''
            assert not await db.fetchval('SELECT count(*) FROM download_components WHERE attempt_id=$1',unknown_id)
            assert not await db.fetchval('SELECT count(*) FROM events WHERE observation_id=$1',unknown_id)
            async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
                async with client.get('http://127.0.0.1:8081/api/unmapped-downloads') as response:
                    view=await response.json();assert response.status==200 and any(x['id']==str(unknown_id) for x in view['items'])
            unknown={**dict(unmapped),'sha256':public_hash,'bytes':len(data),'download_status':200,'public_version':args.unknown_version,'scan_created':False}
        print(json.dumps({'pass':True,'index_receipt':index_receipt,'unknown':unknown,'kind':'composer','subject':module,'version':version,'repository':repository,'repository_created':status==404,'scan_id':scan_id,'findings':len(report['findings']),
                          'inventory_count':len(report['inventory']),'ecosystem_packages':report['inventory'],'purl_type':'composer',
                          'registrations':len(rows),'receipts':receipts,'osv_cache':dict(cache),'standard_composer_client':False,
                          'protocol':'Approved Packagist metadata to GitHub codeload commit path; Nexus raw proxy; no PHP library code executed'},default=str))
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
    index=json.loads(Path(args.publish_index).read_text(encoding='utf-8')) if args.publish_index else None
    source='CONFIG='+repr({'address':address,'password':password,'index':index,'versioned_index':args.versioned_index})+'\n'+Path(__file__).read_text(encoding='utf-8')
    result=subprocess.run(osa+['exec','-i',proxy,'--','python','-','--inside','--run',args.run,'--package',args.package,'--version',args.version,'--unknown-version',args.unknown_version]+(['--unknown'] if args.unknown else []),input=source,capture_output=True,text=True,encoding='utf-8',timeout=480)
    assert result.returncode==0,'Composer acceptance failed: '+result.stdout.strip()
    evidence=json.loads(result.stdout);directory=base/'ingress-runs'/args.run;directory.mkdir(exist_ok=True)
    (directory/'package-evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps({'pass':True,'scan_id':evidence['scan_id'],'registrations':evidence['registrations'],'findings':evidence['findings']}))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--inside',action='store_true');parser.add_argument('--run',required=True);parser.add_argument('--unknown',action='store_true')
    parser.add_argument('--version',default='4.4.0');parser.add_argument('--unknown-version',default='4.4.2')
    parser.add_argument('--package',default='symfony/process')
    parser.add_argument('--publish-index')
    parser.add_argument('--versioned-index',action='store_true')
    args=parser.parse_args();assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run)
    assert re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,99}/[a-z0-9][a-z0-9_.-]{0,99}',args.package)
    if args.versioned_index and not args.publish_index:parser.error('--versioned-index requires --publish-index')
    assert re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',args.version) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',args.unknown_version)
    if args.inside:
        try:asyncio.run(inside(args))
        except Exception as error:
            print(json.dumps({'error':type(error).__name__,'detail':str(error) if isinstance(error,AssertionError) else 'Request failed; credentials omitted'}));raise SystemExit(1)
    else:host(args)
