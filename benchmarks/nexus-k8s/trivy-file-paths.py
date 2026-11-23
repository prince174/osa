"""Preserve per-package Trivy paths without changing Target or legacy evidence."""
import asyncio,json,os
from pathlib import Path
import aiohttp,asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa

async def main():
    for _ in range(60):
        try:db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable database unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('TRUNCATE scans CASCADE')
        paths=['usr/lib/one.jar','app/app.war/WEB-INF/lib/two.jar']
        packages=[{'Name':'fixture:library','Version':'1','Identifier':{'PURL':'pkg:maven/fixture/library@1'},'FilePath':p} for p in paths]
        vulnerabilities=[{'VulnerabilityID':'CVE-PATH-FIXTURE','PkgName':'fixture:library','InstalledVersion':'1','PkgPath':p} for p in paths]
        report={'Results':[{'Target':'Java','Type':'jar','Packages':packages,'Vulnerabilities':vulnerabilities}]}
        findings,inventory=osa.normalize_trivy_report(report)
        assert [p.get('file_path') for p in inventory]==paths,'Trivy FilePath lost'
        assert [f.get('file_path') for f in findings]==paths,'Trivy PkgPath lost'
        assert all(p['target']=='Java' for p in inventory) and all(f['target']=='Java' for f in findings)
        assert osa.report_counts(findings,inventory)['finding_records']==2
        assert osa.report_counts(findings,inventory)['unique_components']==1
        legacy={'Results':[{'Target':'Java','Type':'jar','Packages':[{'Name':'legacy','Version':'1'}],
            'Vulnerabilities':[{'VulnerabilityID':'LEGACY','PkgName':'legacy'}]}]}
        old_findings,old_inventory=osa.normalize_trivy_report(legacy)
        assert 'file_path' not in old_inventory[0] and 'file_path' not in old_findings[0]
        for invalid in [None,{},42,[],False,'']:
            legacy['Results'][0]['Packages'][0]['FilePath']=invalid
            legacy['Results'][0]['Vulnerabilities'][0]['PkgPath']=invalid
            ff,ii=osa.normalize_trivy_report(legacy)
            assert 'file_path' not in ii[0] and 'file_path' not in ff[0]
        os.environ['OSA_ADMIN_TOKEN']='paths-admin-'+'x'*40
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session))) as client:
            for index,(ff,ii) in enumerate([(old_findings,old_inventory),(findings,inventory)]):
                scan=await db.fetchval("INSERT INTO scans(kind,source,subject,version,state,findings,inventory) VALUES('image','docker.io',$1,'sha256:fixture','done',$2::jsonb,$3::jsonb) RETURNING id",'fixture-'+str(index),json.dumps(ff),json.dumps(ii))
                async with client.get('/api/reports/'+str(scan),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    assert response.status==200;result=await response.json()
                assert result['inventory']==ii and result['findings']==ff
                assert json.loads(await db.fetchval('SELECT inventory FROM scans WHERE id=$1',scan))==ii
        print(json.dumps({'pass':True,'inventory_file_path':True,'vulnerability_pkg_path':True,'target_unchanged':True,
            'occurrences_preserved':True,'legacy_not_invented':True,'malformed_paths_ignored':True,'postgres_and_report_api':True,'fixture_only':True}))
    finally:await db.close()
asyncio.run(main())
