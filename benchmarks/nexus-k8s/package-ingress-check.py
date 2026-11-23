"""Regression: cached Maven/npm downloads must each produce a durable receipt.

Runs only against the two named local kind test clusters. Does not redeploy.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

CASES = [
    ('maven', 'osa-cross-maven', 'org/apache/commons/commons-lang3/3.14.0/commons-lang3-3.14.0.jar',
     'org.apache.commons:commons-lang3', '3.14.0', '1ed471194b02f2c6cb734a0cd6f6f107c673afae'),
    ('npm', 'osa-cross-npm', 'lodash/-/lodash-4.17.20.tgz',
     'lodash', '4.17.20', 'b44a9b6297bcb698f1c51a3545a2b3b368d59c52'),
    ('npm', 'osa-cross-npm', '@types/semver/-/semver-7.5.8.tgz',
     '@types/semver', '7.5.8', '8268a8c57a3e4abd25c165ecd36237db7948a55e'),
]


async def inside():
    import aiohttp
    import asyncpg
    run = 'package-regression-'+uuid.uuid4().hex[:16]
    db = await asyncpg.connect(os.environ['DATABASE_URL'])
    address = os.environ['OSA_TEST_NEXUS_ADDRESS']
    receipts = []
    native = '--native' in sys.argv
    aar = '--aar' in sys.argv
    war = '--war' in sys.argv
    assert sum((native, aar, war)) <= 1, 'Choose one artifact mode'
    cases = [('maven','osa-cross-maven',
              'com/google/protobuf/protoc/3.25.5/protoc-3.25.5-linux-x86_64.exe',
              'com.google.protobuf:protoc','3.25.5',None)] if native else CASES
    if aar:cases=[('maven','osa-cross-maven','com/facebook/soloader/soloader/0.10.5/soloader-0.10.5.aar','com.facebook.soloader:soloader','0.10.5',None)]
    if war:cases=[('maven','osa-cross-maven','org/apache/wicket/wicket-examples/9.18.0/wicket-examples-9.18.0.war','org.apache.wicket:wicket-examples','9.18.0',None)]
    expected_count = len(cases)*2
    aar_proof=None
    war_proof=None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45)) as client:
            if war:
                import io,zipfile,xml.etree.ElementTree as ET
                public='https://repo.maven.apache.org/maven2/'+cases[0][2]
                async with client.get(public) as response:
                    assert response.status==200,('Public WAR fixture unavailable',response.status)
                    canonical=await response.read()
                async with client.get(public.removesuffix('.war')+'.pom') as response:
                    assert response.status==200;pom=ET.fromstring(await response.read())
                ns={'m':'http://maven.apache.org/POM/4.0.0'}
                assert pom.findtext('m:artifactId',namespaces=ns)=='wicket-examples'
                assert pom.findtext('m:packaging',namespaces=ns)=='war'
                assert (pom.findtext('m:groupId',namespaces=ns) or pom.findtext('m:parent/m:groupId',namespaces=ns))=='org.apache.wicket'
                assert (pom.findtext('m:version',namespaces=ns) or pom.findtext('m:parent/m:version',namespaces=ns))=='9.18.0'
                with zipfile.ZipFile(io.BytesIO(canonical)) as archive:
                    names=archive.namelist()
                    assert 'WEB-INF/web.xml' in names
                    classes=sum(n.startswith('WEB-INF/classes/') and n.endswith('.class') for n in names)
                    libraries=sum(n.startswith('WEB-INF/lib/') and n.endswith('.jar') for n in names)
                    assert classes>0 and libraries>0
                war_proof={'public_url':public,'sha256':hashlib.sha256(canonical).hexdigest(),'bytes':len(canonical),
                           'pom_packaging':'war','web_xml':True,'class_count':classes,'nested_jars':libraries}
            if aar:
                import io,zipfile,xml.etree.ElementTree as ET
                public='https://repo.maven.apache.org/maven2/'+cases[0][2]
                async with client.get(public) as response:
                    assert response.status==200,('Public AAR fixture unavailable',response.status)
                    canonical=await response.read()
                async with client.get(public.removesuffix('.aar')+'.pom') as response:
                    assert response.status==200;pom=ET.fromstring(await response.read())
                ns={'m':'http://maven.apache.org/POM/4.0.0'}
                assert pom.findtext('m:groupId',namespaces=ns)=='com.facebook.soloader'
                assert pom.findtext('m:artifactId',namespaces=ns)=='soloader' and pom.findtext('m:version',namespaces=ns)=='0.10.5'
                assert pom.findtext('m:packaging',namespaces=ns)=='aar'
                with zipfile.ZipFile(io.BytesIO(canonical)) as archive:
                    assert {'AndroidManifest.xml','classes.jar'}<=set(archive.namelist())
                    with zipfile.ZipFile(io.BytesIO(archive.read('classes.jar'))) as classes:
                        class_count=sum(n.endswith('.class') for n in classes.namelist());assert class_count>0
                aar_proof={'public_url':public,'sha256':hashlib.sha256(canonical).hexdigest(),'sha1':hashlib.sha1(canonical).hexdigest(),'bytes':len(canonical),'pom_packaging':'aar','manifest_present':True,'class_count':class_count}
            for wave in range(2):
                for kind, repository, path, subject, version, expected in cases:
                    number = len(receipts)
                    url = f'http://{address}:31550/repository/{repository}/{path}?osa_run={run}&osa_attempt={number}'
                    if expected is None:
                        async with client.get(f'http://{address}:31550/repository/{repository}/{path}.sha1') as checksum:
                            assert checksum.status == 200, 'Artifact checksum unavailable'
                            expected = (await checksum.text()).strip().split()[0].lower()
                    async with client.get(url, allow_redirects=False) as response:
                        body = await response.read()
                        assert response.status == 200, (subject, response.status)
                        assert hashlib.sha1(body).hexdigest() == expected, subject
                        if native:
                            assert body.startswith(b'\x7fELF'), 'Expected the Linux protoc ELF binary fixture'
                        if aar:assert hashlib.sha256(body).hexdigest()==aar_proof['sha256'] and expected==aar_proof['sha1']
                        if war:assert hashlib.sha256(body).hexdigest()==war_proof['sha256']
                        assert response.headers.get('X-OSA-Registration-Status') == '204', subject
                        receipt_id = uuid.UUID(response.headers['X-OSA-Request-ID'])
                        receipts.append({'id': str(receipt_id), 'kind': kind, 'repository': repository,
                                         'subject': subject, 'version': version, 'wave': wave,
                                         'bytes': len(body), 'sha1': expected})
                        if native:
                            receipts[-1]['format'] = 'ELF (Maven .exe classifier artifact)'
                        if aar:receipts[-1].update(format='Android AAR',sha256=aar_proof['sha256'])
                        if war:receipts[-1].update(format='Java WAR',sha256=war_proof['sha256'])
            assert len({r['id'] for r in receipts}) == expected_count
            deadline = time.monotonic()+120
            while time.monotonic() < deadline:
                rows = await db.fetch('''
                    SELECT a.id,a.kind,a.repository,a.subject,a.version,a.resolved,a.error,
                           e.phase,e.success,s.id AS scan_id,s.state
                    FROM download_attempts a JOIN download_components c ON c.attempt_id=a.id
                    JOIN events e ON e.observation_id=c.observation_id JOIN scans s ON s.id=e.scan_id
                    WHERE a.run_id=$1
                ''', run)
                if len(rows) == expected_count and all(r['phase'] == 'done' and r['state'] == 'done' for r in rows):
                    break
                await asyncio.sleep(1)
            else:
                raise AssertionError('Not all download receipts reached terminal database state')
            assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE run_id=$1', run) == expected_count
            by_id = {str(r['id']): r for r in rows}
            assert len(by_id) == expected_count
            for receipt in receipts:
                row = by_id[receipt['id']]
                assert row['resolved'] and row['success'] and row['state'] == 'done' and not row['error']
                assert all(row[key] == receipt[key] for key in ('kind', 'repository', 'subject', 'version'))
                scan_id = row['scan_id']
                async with client.get(f'http://127.0.0.1:8081/api/reports/{scan_id}',
                                      headers={'Authorization': 'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    assert response.status == 200
                    report = await response.json()
                    assert report['state'] == 'done' and report['subject'] == receipt['subject']
                    assert report['policy_history'], 'GUI report must include saved policy decisions'
                    receipt.update(scan_id=scan_id, findings=len(report['findings']), gui_link=f'/#report-{scan_id}')
                    if aar:
                        assert report['kind']=='maven' and report['inventory'][0]['purl']=='pkg:maven/com.facebook.soloader/soloader@0.10.5'
                    if war:
                        assert report['kind']=='maven' and report['inventory'][0]['purl']=='pkg:maven/org.apache.wicket/wicket-examples@9.18.0'
            if aar:
                cached=await db.fetchrow("SELECT expires_at>now() AS fresh,jsonb_array_length(advisories) AS advisories FROM osv_cache WHERE ecosystem='Maven' AND package=$1 AND version=$2",cases[0][3],cases[0][4])
                assert cached and cached['fresh'];aar_proof['osv_cache']=dict(cached)
            if war:
                cached=await db.fetchrow("SELECT expires_at>now() AS fresh,jsonb_array_length(advisories) AS advisories FROM osv_cache WHERE ecosystem='Maven' AND package=$1 AND version=$2",cases[0][3],cases[0][4])
                assert cached and cached['fresh'];war_proof['osv_cache']=dict(cached)
                print(json.dumps({'pass':True,'run':run,'downloads':expected_count,'missing':0,'duplicates':0,'receipts':receipts,
                                  'war':war_proof,'scope':'WAR public SHA/POM/ZIP and Maven coordinate SCA only; nested JARs and deployed application are not analyzed'}))
                return
        print(json.dumps({'pass': True, 'run': run, 'downloads': expected_count, 'missing': 0, 'duplicates': 0,
                          'receipts': receipts,'aar':aar_proof, 'scope': 'AAR ZIP/POM/public SHA and Maven coordinate SCA only; no nested dependency or malware-content scan' if aar else 'Two real downloads each; SHA-1 and GUI report API verified. Native mode analyzes Maven coordinates; binary is never executed or content-scanned.' if native else 'Two real downloads each; known test Nexus artifacts; GUI report API, no browser in this check'}))
    finally:
        await db.close()


def host():
    if sum(flag in sys.argv for flag in ('--native','--aar','--war'))>1:raise SystemExit('Choose one artifact mode')
    root = Path(__file__).resolve().parent
    active = json.loads((root/'ACTIVE-RUN.json').read_text(encoding='utf-8'))
    if active.get('avoid_deployment_until_terminal'):
        raise SystemExit('Another run is active; regression skipped')
    kube = str(Path(os.environ['TEMP'])/'osa-cross-cluster'/'osa-cross.yaml')
    command = ['kubectl', '--kubeconfig', kube, '-n', 'osa']
    assert subprocess.check_output(command+['config', 'current-context'], text=True).strip() == 'kind-osa-cross'
    nexus = ['kubectl', '--kubeconfig', str(Path(os.environ['TEMP'])/'osa-nexus-e2e.yaml')]
    assert subprocess.check_output(nexus+['config', 'current-context'], text=True).strip() == 'kind-osa-nexus-e2e'
    nodes = json.loads(subprocess.check_output(nexus+['get', 'nodes', '-o', 'json'], text=True))
    node = next(n for n in nodes['items'] if n['metadata']['name']=='osa-nexus-e2e-control-plane')
    address = next(a['address'] for a in node['status']['addresses'] if a['type']=='InternalIP' and ':' not in a['address'])
    pods = json.loads(subprocess.check_output(command+['get','pods','-l','app=osa-proxy','-o','json'],text=True))
    ready = [p for p in pods['items'] if not p['metadata'].get('deletionTimestamp')
             and p['status'].get('phase')=='Running'
             and any(c['type']=='Ready' and c['status']=='True' for c in p['status'].get('conditions',[]))]
    assert ready, 'No ready OSA proxy pod'
    pod = max(ready,key=lambda p:p['metadata']['creationTimestamp'])['metadata']['name']
    native_args = ['--native'] if '--native' in sys.argv else []
    if '--aar' in sys.argv:native_args=['--aar']
    if '--war' in sys.argv:native_args=['--war']
    result = subprocess.run(command+['exec', '-i', pod, '--', 'env', 'OSA_TEST_NEXUS_ADDRESS='+address, 'python', '-', '--inside',*native_args],
                            input=Path(__file__).read_text(encoding='utf-8'), capture_output=True,
                            text=True, encoding='utf-8', timeout=240)
    if result.returncode:
        raise SystemExit(result.stderr)
    evidence = json.loads(result.stdout)
    destination = root/'ingress-runs'/'functional'/('maven-web-war.json' if native_args==['--war'] else 'maven-android-aar.json' if native_args==['--aar'] else 'maven-native-executable.json' if native_args else 'package-ingress-regression.json')
    destination.write_text(json.dumps(evidence, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'pass': evidence['pass'], 'run': evidence['run'], 'downloads': evidence['downloads'],
                      'evidence': str(destination)}))


if __name__ == '__main__':
    asyncio.run(inside()) if '--inside' in sys.argv else host()
