"""Universal RubyGems coordinates, durable replay, OSV cache/outage and GUI API on disposable PG."""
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
        await db.execute("UPDATE settings SET value=value || '{\"osv_gem\":false}'::jsonb WHERE key='feeds'")
        await db.execute(Path('/app/schema.sql').read_text())
        assert not (await ops.setting(db,'feeds'))['osv_gem']
        await db.execute("UPDATE settings SET value=value || '{\"osv_gem\":true}'::jsonb WHERE key='feeds'")
        for path,want in [('gems/rack-2.2.3.gem',('rack','2.2.3')),
            ('gems/my-gem-1-1.0.0.pre.2.gem',('my-gem-1','1.0.0.pre.2')),
            ('gems/RedCloth-4.3.4.gem',('RedCloth','4.3.4'))]:
            assert osa.gem_subject(path)==want,path
        for path in ['specs.4.8.gz','api/v1/dependencies','gems/rack-2.2.3.gem.asc',
                     'gems/../rack-2.2.3.gem','gems/nokogiri-1.16.2-x86_64-linux.gem',
                     'gems/nokogiri-1.16.2-java.gem','gems/foo-1.0-x86-mswin32-80.gem',
                     'gems/foo-1.0-arm64-darwin-23.gem','gems/rack-.gem']:
            assert osa.gem_subject(path) is None,path
        for path in ['gems/foo-1.0-java-17.gem','gems/foo-1.0-custom-os-7.gem',
                     'gems/name-1-platform-like-2.0.gem']:
            assert osa.gem_subject(path) is None,path
        offline=False;calls=[]
        async def feed(request):
            body=await request.json();calls.append(body)
            if offline:raise web.HTTPServiceUnavailable()
            assert body['package']=={'ecosystem':'RubyGems','name':'rack'} and body['version']=='2.2.3'
            return web.json_response({'vulns':[{'id':'GEM-FIXTURE','summary':'Fixture','database_specific':{'severity':'HIGH'}},
                                               {'id':'MAL-GEM-FIXTURE','summary':'Synthetic fixture only'}]})
        app=web.Application();app.router.add_post('/',feed)
        os.environ['OSA_ADMIN_TOKEN']='go-admin-'+'x'*40;os.environ['OSA_INGRESS_TOKEN']='go-ingress-'+'y'*40
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            async with TestServer(app) as server,aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                osa.GEM_OSV=str(server.make_url('/'));key=uuid.uuid4()
                headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET','X-OSA-Kind':'gem',
                         'X-OSA-Source':'https://rubygems.org','X-OSA-Repository':'fixture-go','X-OSA-Request-ID':key.hex,
                         'X-OSA-URI':'/repository/fixture-go/gems/rack-2.2.3.gem'}
                skipped=[]
                for relative,method in [('gems/foo-1.0-java-17.gem','GET'),
                                        ('gems/foo-1.0-custom-os-7.gem','GET'),
                                        ('specs.4.8.gz','GET'),('gems/rack-2.2.3.gem','HEAD')]:
                    ignored=uuid.uuid4();skipped.append(ignored)
                    negative={**headers,'X-OSA-Request-ID':ignored.hex,'X-OSA-Method':method,
                              'X-OSA-URI':'/repository/fixture-go/'+relative}
                    async with client.post('/api/downloads',headers=negative) as response:assert response.status==204
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy));assert await durable_spool.flush(journal,10)
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',key)==1
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=ANY($1::uuid[])',skipped)==0
                row=await ops.claim(db,'gem','fixture',osa.evaluate_saved_policy);assert row
                findings,inventory=await osa.analyze(db,session,row,'/tmp/unused')
                assert {f['type'] for f in findings}=={'vulnerability','malware'}
                assert inventory[0]['purl']=='pkg:gem/rack@2.2.3'
                await ops.complete_event(db,row,findings,inventory,None,osa.evaluate_saved_policy)
                offline=True
                assert await osa.analyze(db,session,row,'/tmp/unused')==(findings,inventory) and len(calls)==1
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem='RubyGems'")
                try:await osa.analyze(db,session,row,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Unavailable feed silently accepted')
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    report=await response.json();assert response.status==200 and len(report['findings'])==2 and report['kind']=='gem'
            journal.close()
        print(json.dumps({'pass':True,'universal_gem_coordinates':True,'idempotent_migration_preserves_disabled_feed':True,
                          'ambiguous_platforms_not_registered':True,'metadata_and_head_not_registered':True,
                          'durable_replay':True,'osv_vulnerability_malware_fixture':True,'fresh_offline_cache':True,
                          'stale_outage_rejected':True,'report_api':True}))
    finally:await db.close()
asyncio.run(main())
