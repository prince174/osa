"""NuGet V3 coordinates, durable replay, OSV cache/outage and GUI API on disposable PG."""
import asyncio,json,os,tempfile,uuid
from pathlib import Path
import aiohttp,asyncpg
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import osa,operations as ops,ingress,durable_spool

async def main():
    for _ in range(60):
        try: db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('TRUNCATE scans,download_attempts CASCADE')
        await db.execute("UPDATE settings SET value=value || '{\"osv_nuget\":false}'::jsonb WHERE key='feeds'")
        await db.execute(Path('/app/schema.sql').read_text())
        assert not (await ops.setting(db,'feeds'))['osv_nuget']
        await db.execute("UPDATE settings SET value=value || '{\"osv_nuget\":true}'::jsonb WHERE key='feeds'")
        for path,want in [('v3/content/0/Newtonsoft.Json/12.0.1/Newtonsoft.Json.12.0.1.nupkg',('newtonsoft.json','12.0.1')),
            ('Newtonsoft.Json/12.0.1',('newtonsoft.json','12.0.1')),
            ('package/TEST/01.02.03.0',('test','1.2.3')),
            ("Packages(Id='Newtonsoft.Json',Version='12.0.1')/$value",('newtonsoft.json','12.0.1')),
            ('v3-flatcontainer/test/01.02.0003.0/test.01.02.0003.0.nupkg',('test','1.2.3')),
            ('v3/content/2/test/1.2.3.4/test.1.2.3.4.nupkg',('test','1.2.3.4')),
            ('v3-flatcontainer/test/1.0.0-RC.1+build/test.1.0.0-RC.1+build.nupkg',('test','1.0.0-rc.1'))]:
            assert osa.nuget_subject(path)==want,path
        for path in ['index.json','v3-flatcontainer/test/index.json','v3/content/0/test/1.0.0/test.nuspec',
                     "Packages(Id='Newtonsoft.Json',Version='12.0.1')",'FindPackagesById()',
                     'package/test/latest','package/../1.0.0',
                     'v3/content/0/test/1.0.0/test.1.0.0.snupkg','v3/content/0/test/1.0.0/other.1.0.0.nupkg',
                     'v3/content/0/test/1.0.0/test.2.0.0.nupkg','v3/content/0/../1.0.0/...1.0.0.nupkg',
                     'v3/content/0/test/2147483648.0.0/test.2147483648.0.0.nupkg']:
            assert osa.nuget_subject(path) is None,path
        for raw,want in [('1','1.0.0'),('1.2','1.2.0'),('01.002.0003.0000','1.2.3'),('1.2.3.4','1.2.3.4')]:
            assert osa.nuget_version(raw)==want
        advisory={'affected':[{'package':{'ecosystem':'NuGet','name':'Newtonsoft.Json'},'ranges':[{'type':'ECOSYSTEM','events':[{'fixed':'13.0.1'}]}]},
                               {'package':{'ecosystem':'NuGet','name':'Newtonsoft.Json.Other'},'ranges':[{'type':'ECOSYSTEM','events':[{'fixed':'99.0.0'}]}]}]}
        assert osa.osv_fixed_versions(advisory,'NuGet','newtonsoft.json')=='13.0.1'
        assert osa.osv_fixed_versions(advisory,'Maven','newtonsoft.json')==''
        offline=False;calls=[]
        async def feed(request):
            body=await request.json();calls.append(body)
            if offline:raise web.HTTPServiceUnavailable()
            assert body['package']=={'ecosystem':'NuGet','name':'newtonsoft.json'} and body['version']=='12.0.1'
            return web.json_response({'vulns':[{'id':'NUGET-FIXTURE','summary':'Fixture','database_specific':{'severity':'HIGH'}},
                                               {'id':'MAL-NUGET-FIXTURE','summary':'Synthetic fixture only'}]})
        app=web.Application();app.router.add_post('/',feed)
        os.environ['OSA_ADMIN_TOKEN']='go-admin-'+'x'*40;os.environ['OSA_INGRESS_TOKEN']='go-ingress-'+'y'*40
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            async with TestServer(app) as server,aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                osa.NUGET_OSV=str(server.make_url('/'));key=uuid.uuid4()
                headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET','X-OSA-Kind':'nuget',
                         'X-OSA-Source':'https://api.nuget.org/v3/index.json','X-OSA-Repository':'fixture-go','X-OSA-Request-ID':key.hex,
                         'X-OSA-URI':'/repository/fixture-go/v3/content/0/newtonsoft.json/12.0.1/newtonsoft.json.12.0.1.nupkg'}
                legacy_ids=[];metadata_ids=[]
                for relative in ['Newtonsoft.Json/12.0.1','package/Newtonsoft.Json/12.0.1',
                                 "Packages(Id='Newtonsoft.Json',Version='12.0.1')/$value"]:
                    item=uuid.uuid4();legacy_ids.append(item)
                    async with client.post('/api/downloads',headers={**headers,'X-OSA-Request-ID':item.hex,'X-OSA-URI':'/repository/fixture-go/'+relative}) as response:assert response.status==204
                for relative in ["Packages(Id='Newtonsoft.Json',Version='12.0.1')",'FindPackagesById()']:
                    item=uuid.uuid4();metadata_ids.append(item)
                    async with client.post('/api/downloads',headers={**headers,'X-OSA-Request-ID':item.hex,'X-OSA-URI':'/repository/fixture-go/'+relative}) as response:assert response.status==204
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy));assert await durable_spool.flush(journal,10)
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',key)==1
                assert await db.fetchval("SELECT count(*) FROM download_attempts WHERE id=ANY($1::uuid[]) AND subject='newtonsoft.json' AND version='12.0.1'",legacy_ids)==3
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=ANY($1::uuid[])',metadata_ids)==0
                row=await ops.claim(db,'nuget','fixture',osa.evaluate_saved_policy);assert row
                findings,inventory=await osa.analyze(db,session,row,'/tmp/unused')
                assert {f['type'] for f in findings}=={'vulnerability','malware'}
                assert inventory[0]['purl']=='pkg:nuget/newtonsoft.json@12.0.1'
                await ops.complete_event(db,row,findings,inventory,None,osa.evaluate_saved_policy)
                offline=True
                assert await osa.analyze(db,session,row,'/tmp/unused')==(findings,inventory) and len(calls)==1
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem='NuGet'")
                try:await osa.analyze(db,session,row,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Unavailable feed silently accepted')
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    report=await response.json();assert response.status==200 and len(report['findings'])==2 and report['kind']=='nuget'
            journal.close()
        print(json.dumps({'pass':True,'nuget_coordinates_and_normalization':True,'idempotent_migration_preserves_disabled_feed':True,
                          'v2_content_registration':True,'v2_metadata_not_registered':True,
                          'durable_replay':True,'osv_vulnerability_malware_fixture':True,'fresh_offline_cache':True,
                          'stale_outage_rejected':True,'report_api':True}))
    finally:await db.close()
asyncio.run(main())
