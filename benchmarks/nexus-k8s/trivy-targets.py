"""Regression: preserve repeated Trivy targets; counts do not rewrite evidence."""
import asyncio
import json
import os
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient, TestServer
import osa
import operations as ops


async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable database unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        vulnerability={'VulnerabilityID':'CVE-FIXTURE','PkgName':'stdlib','InstalledVersion':'v1.0.0','Severity':'HIGH'}
        package={'Name':'stdlib','Version':'v1.0.0','Identifier':{'PURL':'pkg:golang/stdlib@v1.0.0'}}
        report={'Results':[{'Target':path,'Type':'gobinary','Packages':[package],'Vulnerabilities':[vulnerability]}
                           for path in ['usr/bin/one','usr/bin/two']]}
        findings,inventory=osa.normalize_trivy_report(report)
        assert len(findings)==len(inventory)==2
        assert [f['target'] for f in findings]==['usr/bin/one','usr/bin/two']
        assert [p['target'] for p in inventory]==['usr/bin/one','usr/bin/two']
        assert osa.report_counts(findings,inventory)=={
            'finding_records':2,'unique_component_advisories':1,'distinct_advisory_ids':1,
            'inventory_records':2,'unique_components':1,'findings_without_target':0,'inventory_without_target':0}
        legacy_findings=[{k:v for k,v in f.items() if k!='target'} for f in findings]
        legacy_inventory=[{k:v for k,v in p.items() if k!='target'} for p in inventory]
        saved=[]
        for number,(ff,ii) in enumerate([(legacy_findings,legacy_inventory),(findings,inventory)]):
            digest='sha256:'+str(number+1)*64
            await ops.store_events(db,[('image','docker.io','fixture/targets',digest,'fixture','fixture')])
            row=await ops.claim(db,'image','fixture',osa.evaluate_saved_policy)
            assert row
            await ops.complete_event(db,row,ff,ii,None,osa.evaluate_saved_policy)
            saved.append((row['scan_id'],json.loads(await db.fetchval('SELECT findings FROM scans WHERE id=$1',row['scan_id']))))
        os.environ['OSA_ADMIN_TOKEN']='targets-fixture-'+'x'*40
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session))) as client:
            for index,(scan_id,expected) in enumerate(saved):
                async with client.get('/api/reports/'+str(scan_id),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    assert response.status==200
                    result=await response.json()
                assert result['findings']==expected and result['counts']['finding_records']==2
                assert result['counts']['unique_component_advisories']==1
                assert result['counts']['findings_without_target']==(2 if index==0 else 0)
                assert json.loads(await db.fetchval('SELECT findings FROM scans WHERE id=$1',scan_id))==expected
        cyclonedx={'components':[{'type':'library','name':'fixture','version':'1','purl':'pkg:npm/fixture@1'}]}
        ff,ii=osa.normalize_trivy_report(cyclonedx,False)
        assert not ff and ii[0]['purl']=='pkg:npm/fixture@1' and 'target' not in ii[0]
        print(json.dumps({'pass':True,'targets_preserved':True,'occurrences':2,'unique':1,
                          'legacy_unknown_targets':True,'stored_evidence_unchanged':True,'cyclonedx_compatible':True}))
    finally:await db.close()


asyncio.run(main())
