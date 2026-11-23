"""Cold PyPI wheel/sdist via only the named local test Nexus and ingress."""
import argparse
import asyncio
import base64
from datetime import datetime,timezone
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urljoin,urlsplit,urlunsplit
import uuid


class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a' and dict(attrs).get('href'):self.links.append(dict(attrs)['href'])


async def inside(args):
    import aiohttp
    import asyncpg
    base='http://'+CONFIG['nexus_ip']+':31550'
    repository='osa-cross-pypi'
    api=base+'/service/rest/v1'
    async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('admin',CONFIG['password'])) as admin:
        async with admin.get(api+'/repositories/pypi/proxy/'+repository,allow_redirects=False) as response:
            status=response.status
            current=await response.json() if status==200 else None
        if status==404:
            body={'name':repository,'online':True,'storage':{'blobStoreName':'default','strictContentTypeValidation':True},
                  'proxy':{'remoteUrl':'https://pypi.org','contentMaxAge':1440,'metadataMaxAge':1440},
                  'negativeCache':{'enabled':False,'timeToLive':60},
                  'httpClient':{'blocked':False,'autoBlock':False,'connection':{'retries':0,'timeout':45}},
                  'pypi':{'removeQuarantined':False}}
            async with admin.post(api+'/repositories/pypi/proxy',json=body,allow_redirects=False) as response:
                assert response.status==201,('PyPI repository create failed',response.status)
        else:
            assert status==200 and current['proxy']['remoteUrl'].rstrip('/')=='https://pypi.org', 'Existing repository differs; not overwritten'
        async with admin.get(api+'/search/assets',params={'repository':repository,'name':'requests','version':args.version},allow_redirects=False) as response:
            assert response.status==200
            cold=not (await response.json())['items']
        assert cold or args.allow_warm, 'Artifact already cached; choose a new version or explicitly allow warm control'
    started=datetime.now(timezone.utc)
    db=await asyncpg.connect(os.environ['DATABASE_URL'])
    receipts=[]
    try:
        # Anonymous client: Nexus admin credentials never go to PyPI or artifact URLs.
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as client:
            async with client.get('https://pypi.org/pypi/requests/'+args.version+'/json') as response:
                assert response.status==200
                metadata=await response.json()
            releases={item['filename']:item for item in metadata['urls']}
            index=base+'/repository/'+repository+'/simple/requests/'
            with tempfile.TemporaryDirectory() as directory:
                command=['python','-m','pip','download','--disable-pip-version-check','--no-deps','--no-cache-dir',
                         '--only-binary=:all:','--trusted-host',CONFIG['nexus_ip'],'--index-url',base+'/repository/'+repository+'/simple',
                         '--dest',directory,'requests=='+args.version]
                process=await asyncio.create_subprocess_exec(*command,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                output,error=await asyncio.wait_for(process.communicate(),120)
                assert process.returncode==0,'Standard pip download failed'
                archives=list(Path(directory).glob('*.whl'));assert len(archives)==1
                wheel=archives[0];assert hashlib.sha256(wheel.read_bytes()).hexdigest()==releases[wheel.name]['digests']['sha256']
                pip_output=output.decode(errors='replace')
            async with client.get(index) as response:
                assert response.status==200
                parser=Links();parser.feed(await response.text())
            selected=[]
            for extension in ['.whl','.tar.gz']:
                filename=next(name for name in releases if name.endswith(extension))
                href=next(link for link in parser.links if urlsplit(link).path.endswith('/'+filename))
                url=urljoin(index,href);assert url.startswith(base+'/repository/'+repository+'/'),'Artifact bypasses ingress'
                parts=urlsplit(url);url=urlunsplit((parts.scheme,parts.netloc,parts.path,'osa_run='+args.run+'&osa_attempt='+str(len(receipts)),''))
                async with client.get(url,allow_redirects=False) as response:
                    data=await response.read();assert response.status==200
                    assert hashlib.sha256(data).hexdigest()==releases[filename]['digests']['sha256']
                    assert response.headers.get('X-OSA-Registration-Status')=='204'
                    receipt=str(uuid.UUID(response.headers['X-OSA-Request-ID']))
                receipts.append({'id':receipt,'filename':filename,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                rows=await db.fetch("""SELECT a.id,a.uri,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
                    FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id
                    JOIN events e ON e.observation_id=c.observation_id JOIN scans s ON s.id=e.scan_id
                    WHERE a.kind='pypi' AND a.subject='requests' AND a.version=$1 AND a.date>=$2 ORDER BY a.date""",args.version,started)
                if len(rows)>=3 and all(r['phase']=='done' and r['state']=='done' for r in rows):break
                await asyncio.sleep(1)
            assert len(rows)==3 and all(r['resolved'] and r['success'] for r in rows),'Missing or unsuccessful pip/artifact registration'
            assert set(r['id'] for r in rows)>={uuid.UUID(r['id']) for r in receipts}
            scan_id=rows[0]['scan_id']
        async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
            async with client.get('http://127.0.0.1:8081/api/reports/'+str(scan_id)) as response:
                assert response.status==200
                report=await response.json()
        assert report['state']=='done' and report['subject']=='requests' and report['findings']
        assert report['inventory'][0]['purl']=='pkg:pypi/requests@'+args.version
        print(json.dumps({'pass':True,'cold_before':cold,'standard_pip_download':True,'pip_output':pip_output,
                          'registrations':len(rows),'receipts':receipts,'scan_id':scan_id,'subject':'requests',
                          'findings':len(report['findings']),'inventory_count':len(report['inventory']),
                          'ecosystem_packages':report['inventory'],'purl_type':'pypi','kind':'pypi',
                          'version':args.version,'database_rows':[dict(r) for r in rows]},default=str))
    finally:await db.close()


def host(args):
    base=Path(__file__).resolve().parent
    osa=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
    nexus=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml'),'-n','osa']
    for command,expected in [(osa,'kind-osa-cross'),(nexus,'kind-osa-nexus-e2e')]:
        assert subprocess.check_output(command+['config','current-context'],text=True).strip()==expected
    node=json.loads(subprocess.check_output(nexus+['get','node','osa-nexus-e2e-control-plane','-o','json'],text=True))
    address=next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP' and ':' not in a['address'])
    pod=subprocess.check_output(nexus+['get','pods','-l','app=benchmark-nexus','-o','jsonpath={.items[0].metadata.name}'],text=True)
    secret=subprocess.run(nexus+['exec',pod,'--','cat','/nexus-data/admin.password'],capture_output=True,text=True)
    assert secret.returncode==0,'Initial test Nexus password unavailable'
    pods=json.loads(subprocess.check_output(osa+['get','pods','-l','app=osa-proxy','-o','json'],text=True))
    proxy=next(p['metadata']['name'] for p in pods['items'] if p['status']['phase']=='Running' and not p['metadata'].get('deletionTimestamp'))
    source='CONFIG='+repr({'password':secret.stdout.strip(),'nexus_ip':address})+'\n'+Path(__file__).read_text(encoding='utf-8')
    result=subprocess.run(osa+['exec','-i',proxy,'--','python','-','--inside',*sys.argv[1:]],input=source,capture_output=True,text=True,encoding='utf-8',timeout=300)
    if result.returncode:
        raise SystemExit('PyPI acceptance failed: '+result.stdout.strip())
    evidence=json.loads(result.stdout);destination=base/'ingress-runs'/args.run;destination.mkdir(exist_ok=True)
    (destination/'package-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'pass':evidence['pass'],'registrations':evidence['registrations'],'findings':evidence['findings'],
                      'scan_id':evidence['scan_id'],'cold_before':evidence['cold_before'],'evidence':str(destination)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--inside',action='store_true')
    parser.add_argument('--run',required=True);parser.add_argument('--version',default='2.31.0');parser.add_argument('--allow-warm',action='store_true')
    args=parser.parse_args();assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run) and re.fullmatch(r'\d+\.\d+\.\d+',args.version)
    if args.inside:
        try:asyncio.run(inside(args))
        except Exception as exc:
            print(json.dumps({'error':type(exc).__name__,'detail':str(exc) if isinstance(exc,AssertionError) else 'Request failed; credentials omitted'}));raise SystemExit(1)
    else:host(args)
