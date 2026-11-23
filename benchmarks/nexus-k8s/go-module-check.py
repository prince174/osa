"""Go ZIP coordinates, durable replay, OSV cache/outage and GUI API on disposable PG."""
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
        await db.execute("UPDATE settings SET value=value || '{\"osv_go\":false}'::jsonb WHERE key='feeds'")
        await db.execute(Path('/app/schema.sql').read_text())
        assert not (await ops.setting(db,'feeds'))['osv_go']
        await db.execute("UPDATE settings SET value=value || '{\"osv_go\":true}'::jsonb WHERE key='feeds'")
        for path,want in [('golang.org/x/text/@v/v0.3.7.zip',('golang.org/x/text','v0.3.7')),
            ('github.com/!azure/go-test/v2/@v/v2.1.0.zip',('github.com/Azure/go-test/v2','v2.1.0')),
            ('github.com/org/mod/@v/v2.0.0+incompatible.zip',('github.com/org/mod','v2.0.0+incompatible')),
            ('gopkg.in/yaml.v3/@v/v3.0.1.zip',('gopkg.in/yaml.v3','v3.0.1')),
            ('golang.org/x/test/@v/v0.0.0-20200101010101-abcdefabcdef.zip',('golang.org/x/test','v0.0.0-20200101010101-abcdefabcdef'))]:
            assert osa.go_module_subject(path)==want,path
        for path in ['golang.org/x/text/@v/v0.3.7.mod','golang.org/x/text/@v/list','golang.org/x/text/@latest',
                     'golang.org/x/../text/@v/v1.0.0.zip','github.com/!Azure/test/@v/v1.0.0.zip',
                     'github.com/org/test/v2/@v/v1.0.0.zip','github.com/org/test/@v/v2.0.0.zip',
                     'github.com/org/test/@v/v1.0.0+build.zip','github.com/org/test/@v/v1.0.0-01.zip']:
            assert osa.go_module_subject(path) is None,path
        offline=False;calls=[]
        async def feed(request):
            body=await request.json();calls.append(body)
            if offline:raise web.HTTPServiceUnavailable()
            assert body['package']=={'ecosystem':'Go','name':'golang.org/x/text'} and body['version']=='v0.3.7'
            return web.json_response({'vulns':[{'id':'GO-FIXTURE','summary':'Fixture','database_specific':{'severity':'HIGH'}},
                                               {'id':'MAL-GO-FIXTURE','summary':'Synthetic fixture only'}]})
        app=web.Application();app.router.add_post('/',feed)
        os.environ['OSA_ADMIN_TOKEN']='go-admin-'+'x'*40;os.environ['OSA_INGRESS_TOKEN']='go-ingress-'+'y'*40
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            async with TestServer(app) as server,aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                osa.GO_OSV=str(server.make_url('/'));key=uuid.uuid4()
                headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET','X-OSA-Kind':'go',
                         'X-OSA-Source':'https://proxy.golang.org','X-OSA-Repository':'fixture-go','X-OSA-Request-ID':key.hex,
                         'X-OSA-URI':'/repository/fixture-go/golang.org/x/text/@v/v0.3.7.zip'}
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy));assert await durable_spool.flush(journal,10)
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',key)==1
                row=await ops.claim(db,'go','fixture',osa.evaluate_saved_policy);assert row
                findings,inventory=await osa.analyze(db,session,row,'/tmp/unused')
                assert {f['type'] for f in findings}=={'vulnerability','malware'}
                assert inventory[0]['purl']=='pkg:golang/golang.org/x/text@v0.3.7'
                await ops.complete_event(db,row,findings,inventory,None,osa.evaluate_saved_policy)
                offline=True
                assert await osa.analyze(db,session,row,'/tmp/unused')==(findings,inventory) and len(calls)==1
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem='Go'")
                try:await osa.analyze(db,session,row,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Unavailable feed silently accepted')
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    report=await response.json();assert response.status==200 and len(report['findings'])==2 and report['kind']=='go'
            journal.close()
        print(json.dumps({'pass':True,'go_coordinates_and_escape':True,'idempotent_migration_preserves_disabled_feed':True,
                          'durable_replay':True,'osv_vulnerability_malware_fixture':True,'fresh_offline_cache':True,
                          'stale_outage_rejected':True,'report_api':True}))
    finally:await db.close()
asyncio.run(main())
