"""Cargo coordinates, migration, WAL replay, OSV outages and report on disposable PG."""
import asyncio,json,os,tempfile,uuid
from pathlib import Path
import aiohttp,asyncpg
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import osa,operations as ops,ingress,durable_spool

async def main():
    for _ in range(60):
        try:db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute("UPDATE settings SET value=value || '{\"osv_cargo\":false}'::jsonb WHERE key='feeds'")
        await db.execute(Path('/app/schema.sql').read_text())
        assert not (await ops.setting(db,'feeds'))['osv_cargo']
        await db.execute("UPDATE settings SET value=value || '{\"osv_cargo\":true}'::jsonb WHERE key='feeds'")
        for path,want in [('time/time-0.1.44.crate',('time','0.1.44')),('my_crate/my_crate-1.2.3-rc.1+meta.crate',('my_crate','1.2.3-rc.1+meta'))]:
            assert osa.cargo_subject(path)==want,path
        negative=['config.json','ti/me/time','time/other-0.1.44.crate','../time-0.1.44.crate','time/time-0.1.44.crate.asc',
                  'time/time-01.2.3.crate','time/time-1.2.crate','time/time-1.2.3-01.crate','time/time-.crate','1bad/1bad-1.0.0.crate']
        for path in negative:assert osa.cargo_subject(path) is None,path
        offline=False;calls=[]
        async def feed(request):
            body=await request.json();calls.append(body)
            if offline:raise web.HTTPServiceUnavailable()
            assert body['package']=={'ecosystem':'crates.io','name':'time'} and body['version']=='0.1.44'
            return web.json_response({'vulns':[{'id':'CARGO-FIXTURE','summary':'Fixture','database_specific':{'severity':'HIGH'}},
                                               {'id':'MAL-CARGO-FIXTURE','summary':'Synthetic fixture only'}]})
        app=web.Application();app.router.add_post('/',feed)
        os.environ['OSA_ADMIN_TOKEN']='cargo-admin-'+'x'*40;os.environ['OSA_INGRESS_TOKEN']='cargo-ingress-'+'y'*40
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            async with TestServer(app) as server,aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                osa.CARGO_OSV=str(server.make_url('/'));key=uuid.uuid4()
                headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET','X-OSA-Kind':'cargo',
                    'X-OSA-Source':'https://static.crates.io/crates','X-OSA-Repository':'fixture-cargo','X-OSA-Request-ID':key.hex,
                    'X-OSA-URI':'/repository/fixture-cargo/time/time-0.1.44.crate'}
                skipped=[]
                for relative,method in [(p,'GET') for p in negative]+[('time/time-0.1.44.crate','HEAD')]:
                    ignored=uuid.uuid4();skipped.append(ignored)
                    async with client.post('/api/downloads',headers={**headers,'X-OSA-Request-ID':ignored.hex,'X-OSA-Method':method,
                        'X-OSA-URI':'/repository/fixture-cargo/'+relative}) as response:assert response.status==204
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy));assert await durable_spool.flush(journal,10)
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',key)==1
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=ANY($1::uuid[])',skipped)==0
                row=await ops.claim(db,'cargo','fixture',osa.evaluate_saved_policy);assert row
                findings,inventory=await osa.analyze(db,session,row,'/tmp/unused')
                assert {f['type'] for f in findings}=={'vulnerability','malware'} and inventory[0]['purl']=='pkg:cargo/time@0.1.44'
                await ops.complete_event(db,row,findings,inventory,None,osa.evaluate_saved_policy)
                offline=True
                assert await osa.analyze(db,session,row,'/tmp/unused')==(findings,inventory) and len(calls)==1
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem='crates.io'")
                try:await osa.analyze(db,session,row,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Unavailable feed silently accepted')
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    report=await response.json();assert response.status==200 and len(report['findings'])==2 and report['kind']=='cargo'
            journal.close()
        print(json.dumps({'pass':True,'cargo_coordinates':True,'migration_preserves_disabled_feed':True,'metadata_head_invalid_paths_ignored':True,
            'durable_uuid_replay':True,'osv_vulnerability_malware_fixture':True,'fresh_offline_cache':True,'stale_outage_rejected':True,'report_api':True}))
    finally:await db.close()
asyncio.run(main())
