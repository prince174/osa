"""Reconcile a completed OCI control with real inventory, PURL cache and GUI API."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import subprocess
import sys


async def inside(args):
    import aiohttp
    import asyncpg
    import osa
    db=await asyncpg.connect(os.environ['DATABASE_URL'])
    try:
        row=await db.fetchrow("SELECT id,state,findings,inventory FROM scans WHERE kind='image' AND subject=$1 AND version=$2",args.name,args.digest)
        assert row and row['state']=='done', 'Image analysis has not completed'
        inventory=json.loads(row['inventory'])
        packages=[p for p in inventory if (p.get('purl') or '').startswith('pkg:'+args.purl_type+'/')]
        assert packages, 'Expected ecosystem absent from real inventory'
        if args.require_rpm_evr:
            assert args.purl_type=='rpm'
            for package in packages:
                assert package.get('base_version') and package.get('release') and type(package.get('epoch')) is int
                version=package['base_version']+'-'+package['release']
                if package['epoch']:version=str(package['epoch'])+':'+version
                assert package['version']==version, 'RPM EVR inconsistent with preserved metadata'
        if args.require_file_paths:
            assert any(p.get('file_path') for p in packages), 'No component file paths saved'
        purls=list({p['purl'] for p in packages})
        assert len(purls)>=args.min_purls, 'Too few distinct package PURLs for this acceptance'
        rows=await db.fetch("SELECT package,advisories,expires_at>now() AS fresh,expires_at::text FROM osv_cache WHERE endpoint=$1 AND ecosystem='PURL' AND package=ANY($2::text[])",osa.OSV_BATCH,purls)
        osv_applicable=args.purl_type in osa.OSV_PURL_TYPES
        if osv_applicable:
            assert len(rows)==len(purls) and all(r['fresh'] for r in rows), 'Missing or stale PURL evidence'
        else:
            assert not rows, 'Unsupported OS PURLs unexpectedly cached as an OSV MAL query'
        cache=[]
        for cached in rows:
            advisories=json.loads(cached['advisories'])
            cache.append({'package':cached['package'],'advisories':len(advisories),
                          'malware_advisories':sum(a['id'].startswith('MAL-') for a in advisories),
                          'fresh':cached['fresh'],'expires_at':cached['expires_at']})
        physical=await db.fetchval("""SELECT count(*) FROM states st JOIN events e ON e.id=st.event_id
            JOIN download_components c ON c.observation_id=e.observation_id
            JOIN download_attempts a ON a.id=c.attempt_id WHERE a.run_id=$1 AND st.state='processing'""",args.run)
        assert physical==args.expected_scans, 'Unexpected number of physical scans'
        assert await db.fetchval('SELECT count(*) FROM image_results WHERE digest=$1',args.digest)==1
        saved=await db.fetchrow('SELECT result_id::text,scanned_at::text FROM image_results WHERE digest=$1',args.digest)
        linked=await db.fetchval("""SELECT count(*) FROM download_attempts a
            JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
            WHERE a.run_id=$1 AND EXISTS(SELECT 1 FROM policy_evaluations p
              WHERE p.event_id=e.id AND p.image_result_id=$2::uuid AND p.image_digest=$3)""",
            args.run,saved['result_id'],args.digest)
        inline=await db.fetchval("""SELECT count(*) FROM download_attempts a
            JOIN download_components c ON c.attempt_id=a.id JOIN events e ON e.observation_id=c.observation_id
            WHERE a.run_id=$1 AND e.result_digest=$3 AND EXISTS(SELECT 1 FROM policy_evaluations p
              JOIN image_result_versions v ON v.id=$2::uuid WHERE p.event_id=e.id
              AND p.image_result_id IS NULL AND p.findings=v.findings AND p.inventory=v.inventory)
              AND NOT EXISTS(SELECT 1 FROM policy_evaluations p WHERE p.event_id=e.id
                AND p.image_result_id=$2::uuid AND p.image_digest=$3)""",
            args.run,saved['result_id'],args.digest)
        assert linked+inline==args.expected_downloads, 'Run events lack matching immutable policy evidence'
        async with aiohttp.ClientSession(headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as client:
            async with client.get('http://127.0.0.1:8081/api/reports/'+str(row['id'])) as response:
                assert response.status==200
                report=await response.json()
                assert report['state']=='done' and report['inventory']==inventory
                if args.require_targets:
                    assert all(p.get('target') for p in packages), 'Package targets are missing'
                    assert all(f.get('target') for f in report['findings'] if f.get('source')=='Trivy'), 'Trivy finding targets are missing'
                    assert report['counts']['inventory_records']==len(inventory)
        findings=json.loads(row['findings'])
        print(json.dumps({'pass':True,'subject':args.name,'digest':args.digest,'scan_id':row['id'],
                          'purl_type':args.purl_type,'inventory_count':len(inventory),'ecosystem_packages':packages,
                          'ecosystem_package_occurrences':len(packages),'unique_ecosystem_purls':len(purls),
                          'distinct_ecosystem_targets':len({p['target'] for p in packages if p.get('target')}),
                          'ecosystem_packages_with_file_path':sum(bool(p.get('file_path')) for p in packages),
                          'findings_with_file_path':sum(bool(f.get('file_path')) for f in findings),
                          'report_counts':report.get('counts'),
                          'osv_purl_cache':cache,'public_osv_batch':osa.OSV_BATCH.startswith('https://api.osv.dev/'),
                          'osv_purl_applicable':osv_applicable,
                          'image_malware_eligibility':report.get('image_malware_eligibility'),
                          'physical_scans':physical,'findings':len(findings),
                          'saved_result':dict(saved),'policy_events_linked_to_result':linked,
                          'policy_events_with_inline_snapshot':inline,
                          'distinct_advisory_ids':len({f['id'] for f in findings}),
                          'unique_component_advisories':len({(f['id'],f['type'],f['component'],f.get('version'),f.get('source')) for f in findings}),
                          'malware_findings':sum(f['type']=='malware' for f in findings)}))
    finally:await db.close()


def host(args):
    base=Path(__file__).resolve().parent
    result=json.loads((base/'ingress-runs'/args.run/'result.json').read_text())
    assert result['pass'] and result['image']==args.name+'@'+args.digest, 'Load result/digest mismatch'
    command=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
    assert subprocess.check_output(command+['config','current-context'],text=True).strip()=='kind-osa-cross'
    pods=json.loads(subprocess.check_output(command+['get','pods','-l','app=osa-proxy','-o','json'],text=True))
    ready=[p for p in pods['items'] if p['status']['phase']=='Running' and not p['metadata'].get('deletionTimestamp')]
    assert ready
    pod=max(ready,key=lambda p:p['metadata']['creationTimestamp'])['metadata']['name']
    result=subprocess.run(command+['exec','-i',pod,'--','python','-','--inside',*sys.argv[1:]],
                          input=Path(__file__).read_text(encoding='utf-8'),capture_output=True,text=True,encoding='utf-8',timeout=90)
    if result.returncode:raise SystemExit(result.stderr)
    evidence=json.loads(result.stdout)
    destination=base/'ingress-runs'/args.run/'inventory-evidence.json'
    destination.write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'pass':True,'inventory_count':evidence['inventory_count'],
                      'ecosystem_packages':len(evidence['ecosystem_packages']),'purl_type':args.purl_type,
                      'unique_ecosystem_purls':evidence['unique_ecosystem_purls'],
                      'physical_scans':evidence['physical_scans'],'findings':evidence['findings'],
                      'evidence':str(destination)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inside',action='store_true')
    parser.add_argument('--run',required=True)
    parser.add_argument('--name',required=True)
    parser.add_argument('--digest',required=True)
    parser.add_argument('--purl-type',required=True,choices=['cargo','composer','deb','rpm','gem','golang','maven','npm','nuget','pypi'])
    parser.add_argument('--expected-scans',type=int,default=1)
    parser.add_argument('--expected-downloads',type=int,default=2)
    parser.add_argument('--min-purls',type=int,default=1)
    parser.add_argument('--require-targets',action='store_true')
    parser.add_argument('--require-file-paths',action='store_true')
    parser.add_argument('--require-rpm-evr',action='store_true')
    args=parser.parse_args()
    assert re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run)
    assert re.fullmatch(r'sha256:[a-f0-9]{64}',args.digest)
    assert 0<=args.expected_scans<=100
    assert 1<=args.min_purls<=100000 and 1<=args.expected_downloads<=1000000
    asyncio.run(inside(args)) if args.inside else host(args)
