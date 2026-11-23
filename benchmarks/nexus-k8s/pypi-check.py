"""PyPI coordinates, migration, durable ingress, scanner and feed outage on test PG."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import uuid

import aiohttp
import asyncpg
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import osa
import operations as ops
import ingress
import durable_spool


async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable database unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute("UPDATE settings SET value=value || '{\"osv_pypi\":false}'::jsonb WHERE key='feeds'")
        await db.execute(Path('/app/schema.sql').read_text())
        assert not (await ops.setting(db,'feeds'))['osv_pypi']
        await db.execute("UPDATE settings SET value=value || '{\"osv_pypi\":true}'::jsonb WHERE key='feeds'")
        for filename,expected in [
            ('packages/requests-2.31.0-py3-none-any.whl',('requests','2.31.0')),
            ('packages/Foo_Bar-1.0rc1-2-py3-none-any.whl',('foo-bar','1.0rc1')),
            ('packages/foo-bar-1.0.tar.gz',('foo-bar','1.0')),
            ('packages/Foo.Bar-1.0.zip',('foo-bar','1.0'))]:
            assert osa.pypi_subject(filename)==expected,(filename,osa.pypi_subject(filename))
        for path in ['simple/requests','packages/requests-2.31.0.whl','../requests-2.31.0.tar.gz',
                     'packages/requests-2.31.0-py3-none-any.whl.metadata','packages/-1.0.tar.gz']:
            assert osa.pypi_subject(path) is None,path
        offline=False;calls=[]
        async def feed(request):
            query=await request.json();calls.append(query)
            assert query['package']=={'ecosystem':'PyPI','name':'requests'}
            if offline:return web.Response(status=503)
            return web.json_response({'vulns':[{'id':'MAL-PYPI-FIXTURE'},
                {'id':'CVE-PYPI-FIXTURE','database_specific':{'severity':'HIGH'},'affected':[{
                    'package':{'ecosystem':'PyPI','name':'requests'},'ranges':[{'type':'ECOSYSTEM','events':[{'fixed':'3.0'}]}]}]}]})
        app=web.Application();app.router.add_post('/',feed)
        os.environ['OSA_ADMIN_TOKEN']='pypi-admin-'+'x'*40
        os.environ['OSA_INGRESS_TOKEN']='pypi-ingress-'+'y'*40
        os.environ['OSA_SCAN_EVERY_EVENT']='1'
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress',Path(directory))
            async with TestServer(app) as server,aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,journal))) as client:
                osa.PYPI_OSV=str(server.make_url('/'))
                request_id=uuid.uuid4()
                headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET',
                         'X-OSA-Request-ID':request_id.hex,'X-OSA-Kind':'pypi','X-OSA-Source':'https://pypi.org',
                         'X-OSA-Repository':'osa-cross-pypi','X-OSA-URI':'/repository/osa-cross-pypi/packages/requests-2.31.0-py3-none-any.whl'}
                for _ in range(2):
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                task=asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy))
                assert await durable_spool.flush(journal,10)
                task.cancel();await asyncio.gather(task,return_exceptions=True)
                assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=$1',request_id)==1
                row=await ops.claim(db,'pypi','fixture',osa.evaluate_saved_policy);assert row
                ff,ii=await osa.analyze(db,session,row,'/tmp/unused')
                assert {f['type'] for f in ff}=={'malware','vulnerability'} and ii[0]['purl']=='pkg:pypi/requests@2.31.0'
                await ops.complete_event(db,row,ff,ii,None,osa.evaluate_saved_policy)
                offline=True
                assert await osa.analyze(db,session,row,'/tmp/unused')==(ff,ii) and len(calls)==1
                await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE ecosystem='PyPI'")
                try:await osa.analyze(db,session,row,'/tmp/unused')
                except aiohttp.ClientResponseError as exc:assert exc.status==503
                else:raise AssertionError('Unavailable feed became clean result')
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    result=await response.json();assert result['state']=='done' and len(result['findings'])==2
                assert json.loads(await db.fetchval("SELECT advisories FROM osv_cache WHERE ecosystem='PyPI'"))
                await ops.store_events(db,[('pypi','https://pypi.org','requests','2.31.0','osa-cross-pypi','fixture-outage')])
                failed=await ops.claim(db,'pypi','fixture',osa.evaluate_saved_policy);assert failed
                try:await osa.analyze(db,session,failed,'/tmp/unused')
                except aiohttp.ClientResponseError:
                    await ops.complete_event(db,failed,[],[],'HTTP 503 fixture feed unavailable',osa.evaluate_saved_policy)
                else:raise AssertionError('Expired feed outage did not fail new attempt')
                # Advance only the disposable fixture lease clock; exercise all three retries.
                for _ in range(2):
                    await db.execute("UPDATE events SET lease_until=now()-interval '1 second' WHERE id=$1",failed['event_id'])
                    failed=await ops.claim(db,'pypi','fixture',osa.evaluate_saved_policy);assert failed
                    try:await osa.analyze(db,session,failed,'/tmp/unused')
                    except aiohttp.ClientResponseError:
                        await ops.complete_event(db,failed,[],[],'HTTP 503 fixture feed unavailable',osa.evaluate_saved_policy)
                    else:raise AssertionError('Unavailable feed retry became successful')
                assert failed['attempts']==3
                async with client.get('/api/reports/'+str(row['scan_id']),headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                    failed_report=await response.json();assert failed_report['state']=='error' and '503' in failed_report['error']
                assert json.loads(await db.fetchval('SELECT findings FROM policy_evaluations WHERE scan_id=$1 AND findings IS NOT NULL ORDER BY id DESC LIMIT 1',row['scan_id']))==ff
            journal.close()
        print(json.dumps({'pass':True,'coordinates_and_negative_cases':True,'idempotent_migration':True,
                          'durable_uuid_replay':True,'pypi_inventory':True,'vulnerability_and_malware':True,
                          'fresh_offline_cache':True,'stale_outage_rejected':True,'error_not_clean_report':True,'evidence_preserved':True}))
    finally:await db.close()


asyncio.run(main())
