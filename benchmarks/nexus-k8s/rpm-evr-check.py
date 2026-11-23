"""RPM EVR from Trivy raw fields, exact software policies and immutable PG evidence."""
import asyncio,json,os
from pathlib import Path
import aiohttp,asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa,operations as ops

async def main():
    for _ in range(60):
        try:db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('TRUNCATE scans,image_results,image_result_versions,image_scan_leases CASCADE')
        packages=[{'Name':'fixture-lib','Version':'1.21.1','Release':r,'Epoch':2,'Arch':'x86_64',
            'Identifier':{'PURL':'pkg:rpm/alma/fixture-lib@2%3A1.21.1-'+r}} for r in ('10.el9','11.el9')]
        packages += [{'Name':'zero','Version':'1.0~rc1^git','Release':'2.el9','Epoch':0,'Identifier':{'PURL':'pkg:rpm/alma/zero@1.0~rc1%5Egit-2.el9'}},
            {'Name':'implicit-zero','Version':'1.2','Release':'3.el9','Identifier':{'PURL':'pkg:rpm/alma/implicit-zero@1.2-3.el9'}},
            {'Name':'no-release','Version':'1.2','Identifier':{'PURL':'pkg:rpm/alma/no-release@1.2'}}]
        findings,inventory=osa.normalize_trivy_report({'Results':[{'Target':'fixture (alma 9)','Type':'alma','Packages':packages}]})
        assert inventory[0]['version']=='2:1.21.1-10.el9','RPM release/epoch lost'
        assert inventory[1]['version']=='2:1.21.1-11.el9'
        assert inventory[0]['base_version']=='1.21.1' and inventory[0]['release']=='10.el9' and inventory[0]['epoch']==2 and inventory[0]['arch']=='x86_64'
        assert inventory[0]['purl']==packages[0]['Identifier']['PURL']
        assert inventory[2]['version']=='1.0~rc1^git-2.el9' and inventory[2]['epoch']==0
        assert inventory[3]['version']=='1.2-3.el9' and inventory[3]['epoch']==0
        assert inventory[4]['version']=='1.2' and 'release' not in inventory[4]
        other={'Name':'other','Version':'1.2-r3','Release':'unrelated','Epoch':2,'Identifier':{'PURL':'pkg:apk/alpine/other@1.2-r3'}}
        _,unchanged=osa.normalize_trivy_report({'Results':[{'Type':'alpine','Packages':[other]}]})
        assert unchanged==[osa.package_record('other','1.2-r3','alpine',other['Identifier']['PURL'])]
        malformed={'Name':'bad','Version':None,'Release':{},'Epoch':True,'Arch':[],'Identifier':{'PURL':'pkg:rpm/alma/bad'}}
        _,unknown=osa.normalize_trivy_report({'Results':[{'Packages':[malformed]}]});assert unknown[0]['version'] is None and 'epoch' not in unknown[0]
        rule={'name':'Exact RPM EVR','kind':'software','enabled':True,'package':'fixture-lib','version':'2:1.21.1-10.el9'}
        assert osa.evaluate_policies([],inventory,[rule])==(1,['Exact RPM EVR'])
        for version in ('1.21.1','2:1.21.1-12.el9','3:1.21.1-10.el9'):
            assert osa.evaluate_policies([],inventory,[{**rule,'version':version}])==(0,[])
        await db.execute('INSERT INTO policies(rules) VALUES($1::jsonb)',json.dumps([rule]))
        digest='sha256:'+'d'*64;event=('image','docker.io','rpm-evr-fixture',digest,'fixture','fixture')
        await ops.store_events(db,[event]);row=await ops.claim(db,'image','fixture',osa.evaluate_saved_policy);assert row
        await ops.complete_event(db,row,findings,inventory,None,osa.evaluate_saved_policy)
        os.environ['OSA_ADMIN_TOKEN']='rpm-evr-fixture-'+'x'*40
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session))) as client:
            async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                assert response.status==200;report=await response.json()
            assert report['inventory']==inventory
            assert report['violations']==1 and report['matched_policies']==['Exact RPM EVR']
            assert report['policy_history'][0]['matched_policies']==['Exact RPM EVR']
        assert json.loads(await db.fetchval('SELECT inventory FROM image_results WHERE digest=$1',digest))==inventory
        await ops.store_events(db,[event]);assert await ops.claim(db,'image','fixture',osa.evaluate_saved_policy) is None
        assert await db.fetchval('SELECT success AND reused FROM events WHERE scan_id=$1 ORDER BY id DESC LIMIT 1',row['scan_id'])
        print(json.dumps({'pass':True,'release_epoch_arch_preserved':True,'zero_epoch_implicit_and_explicit':True,'special_version_characters':True,
            'different_releases_distinguished':True,'exact_software_policy':True,'non_rpm_unchanged':True,'missing_metadata_not_invented':True,
            'postgres_report_digest_reuse':True,'fixture_only':True}))
    finally:await db.close()
asyncio.run(main())
