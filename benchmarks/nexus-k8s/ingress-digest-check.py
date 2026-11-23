import asyncio
import json
import os
import tempfile
import uuid
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient, TestServer
import osa
import operations as ops
import image_store
import ingress
import durable_spool


async def main():
    for _ in range(60):
        try:
            db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres', min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Disposable PostgreSQL did not become ready')
    await db.execute(Path('/app/schema.sql').read_text())
    await db.execute(Path('/app/schema.sql').read_text())
    os.environ['OSA_ADMIN_TOKEN'] = 'test-admin-' + 'x'*40
    os.environ['OSA_INGRESS_TOKEN'] = 'test-ingress-' + 'y'*40
    digest = 'sha256:' + 'a'*64
    other = 'sha256:' + 'b'*64
    event = ('image','docker.io','library/test',digest,'ingress-docker','/v2/library/test/manifests/'+digest)
    await ops.store_events(db,[event]*50+[("image","docker.io","mirror/test",digest,"mirror","same-digest")]*50)
    first = await ops.claim(db,'image','first',osa.evaluate_saved_policy)
    assert first and await ops.claim(db,'image','second',osa.evaluate_saved_policy) is None
    await ops.complete_event(db,first,[],[{'name':'fixture','version':'1','purl':'pkg:npm/fixture@1'}],None,osa.evaluate_saved_policy)
    assert await ops.claim(db,'image','second',osa.evaluate_saved_policy) is None
    assert await db.fetchval("SELECT count(*) FROM events WHERE phase='done'") == 100
    assert await db.fetchval('SELECT count(*) FROM image_results') == 1
    historical_result = await db.fetchval('SELECT image_result_id FROM policy_evaluations WHERE image_result_id IS NOT NULL LIMIT 1')
    assert historical_result is not None
    assert await db.fetchval("SELECT count(*) FROM states WHERE state='processing'") == 1
    # Cached results override the stress-test flag and are reusable across repositories.
    os.environ['OSA_SCAN_EVERY_EVENT'] = '1'
    await db.execute('INSERT INTO policies(rules) VALUES($1::jsonb)',json.dumps([
        {'name':'No fixture','kind':'software','enabled':True,'package':'fixture','version':''}]))
    await ops.store_events(db,[('image','docker.io','mirror/test',digest,'mirror','cached')])
    assert await ops.claim(db,'image','third',osa.evaluate_saved_policy) is None
    assert await db.fetchval('SELECT violations FROM policy_evaluations ORDER BY id DESC LIMIT 1') == 1
    assert await db.fetchval("SELECT count(*) FROM states WHERE state='processing'") == 1
    await ops.store_events(db,[('image','docker.io','library/unknown',other,'ingress-docker','unknown')])
    unknown = await ops.claim(db,'image','unknown',osa.evaluate_saved_policy)
    assert unknown and unknown['version'] == other
    with tempfile.TemporaryDirectory() as directory:
        os.environ['OSA_SPOOL_DIR'] = directory
        journal = durable_spool.Journal('ingress','test')
        completions = durable_spool.Journal('completions','test')
        writer = durable_spool.BatchWriter(journal)
        batching = asyncio.create_task(writer.run())
        async with aiohttp.ClientSession() as session, TestClient(TestServer(osa.admin_app(db,session,writer,completions))) as client:
            header = {'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}
            for bad in [0,-1,3651,True,'30']:
                config = {'enabled':True,'image_days':bad,'event_days':90,'log_days':30,'audit_days':90}
                async with await client.put('/api/retention',headers=header,json=config) as response:
                    assert response.status == 400
            async with await client.get('/api/retention') as response:
                assert response.status == 401
            async with await client.get('/api/retention',headers=header) as response:
                assert (await response.json())['images'] == 1
            headers = {'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],
                       'X-OSA-Method':'GET','X-OSA-Kind':'image','X-OSA-Source':'docker.io',
                       'X-OSA-Repository':'ingress-docker','X-OSA-Request-ID':uuid.uuid4().hex,
                       'X-OSA-URI':event[-1]+'?token=private-fixture&osa_run=safe-run&osa_attempt=7'}
            for _ in range(2):
                async with await client.post('/api/downloads',headers=headers) as response:
                    assert response.status == 204
            assert 'private-fixture' not in json.dumps(journal.peek(10))
            async with await client.post('/api/downloads/settings',headers=headers) as response:
                assert response.status == 200 and (await response.json())['log_days'] == 30
            task = asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy))
            assert await durable_spool.flush(journal,10)
            task.cancel(); await asyncio.gather(task,return_exceptions=True)
            assert await db.fetchval('SELECT count(*) FROM download_attempts') == 1
            assert await db.fetchval('SELECT count(*) FROM download_components') == 1
            assert await db.fetchval('SELECT count(*) FROM events WHERE observation_id=$1',uuid.UUID(headers['X-OSA-Request-ID'])) == 1
            totals = await db.fetchrow("SELECT * FROM ingress_runs WHERE run_id='safe-run'")
            assert totals['registered']==totals['analyzed']==totals['reused']==1 and totals['failed']==0
            # A mutable tag must bind to the digest delivered by Nexus, never a fresh registry lookup.
            tag_id = uuid.uuid4()
            headers.update({'X-OSA-Request-ID':tag_id.hex,'X-OSA-URI':'/v2/library/test/manifests/latest'})
            async with await client.post('/api/downloads',headers=headers) as response:
                assert response.status == 204
            task = asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy))
            assert await durable_spool.flush(journal,10)
            assert not await db.fetchval('SELECT resolved FROM download_attempts WHERE id=$1',tag_id)
            assert await db.fetchval("SELECT count(*) FROM scans WHERE version='latest'") == 0
            completion = {'request_id':str(tag_id),'status':200,'digest':digest}
            for _ in range(2):
                async with await client.post('/api/downloads/complete',headers=headers,json=completion) as response:
                    assert response.status == 204
            delivered = asyncio.create_task(ingress.record_completions(db,completions,osa.evaluate_saved_policy))
            assert await durable_spool.flush(completions,10)
            assert await db.fetchval('SELECT response_digest FROM download_attempts WHERE id=$1',tag_id) == digest
            assert await db.fetchval('SELECT count(*) FROM events WHERE observation_id=$1',uuid.uuid5(tag_id,digest)) == 1
            assert await db.fetchval('SELECT count(*) FROM download_components WHERE attempt_id=$1',tag_id) == 1
            for job in (task,delivered):
                job.cancel()
            await asyncio.gather(task,delivered,return_exceptions=True)
        journal.close()
        completions.close()
        batching.cancel()
        await asyncio.gather(batching,return_exceptions=True)
    # A completed digest also settles an expired in-flight event after worker failure.
    await ops.store_events(db,[event])
    abandoned = await db.fetchval('SELECT max(id) FROM events')
    await db.execute("UPDATE events SET phase='processing',attempts=1,lease_until=now()-interval '1 second',error='old failure' WHERE id=$1",abandoned)
    await db.execute("INSERT INTO states(event_id,state) VALUES($1,'processing')",abandoned)
    await db.execute("INSERT INTO image_scan_leases VALUES($1,$2,now()-interval '1 second')",digest,abandoned)
    assert await ops.claim(db,'image','recovery',osa.evaluate_saved_policy) is None
    recovered = await db.fetchrow('SELECT phase,reused,error FROM events WHERE id=$1',abandoned)
    assert recovered['phase']=='done' and recovered['reused'] and recovered['error'] is None
    assert not await db.fetchval('SELECT true FROM image_scan_leases WHERE event_id=$1',abandoned)
    # A worker that lost ownership cannot publish its stale result.
    await db.execute('UPDATE image_scan_leases SET event_id=$2 WHERE digest=$1',other,unknown['event_id']+1000000)
    previous_lease = await db.fetchval('SELECT lease_until FROM events WHERE id=$1',unknown['event_id'])
    try:
        await asyncio.wait_for(ops.heartbeat_lease(db,unknown),20)
    except RuntimeError as exc:
        assert str(exc) == 'Digest lease lost'
    else:
        raise AssertionError('Heartbeat must stop when digest ownership is lost')
    assert await db.fetchval('SELECT lease_until FROM events WHERE id=$1',unknown['event_id']) == previous_lease
    await ops.complete_event(db,unknown,[],[],None,osa.evaluate_saved_policy)
    assert not await db.fetchval('SELECT true FROM image_results WHERE digest=$1',other)
    await db.execute("UPDATE image_results SET scanned_at=now()-interval '31 days'")
    await db.execute("UPDATE image_result_versions SET scanned_at=now()-interval '31 days'")
    await ops.store_events(db,[event])
    expired = await ops.claim(db,'image','expired',osa.evaluate_saved_policy)
    assert expired and expired['version'] == digest
    retention = await ops.setting(db,'retention')
    await ops.save_setting(db,'retention',{**retention,'enabled':False})
    assert not (await image_store.cleanup(db))[0]
    changed,detail = await image_store.cleanup(db,manual=True)
    assert changed and await db.fetchval('SELECT count(*) FROM image_results') == 0
    assert await db.fetchval("SELECT phase FROM events WHERE id=$1",expired['event_id']) == 'processing'
    assert await db.fetchval('SELECT count(*) FROM image_result_versions WHERE id=$1',historical_result) == 1
    new_findings = [{'id':'CVE-TEST','type':'vulnerability','severity':'HIGH','component':'fixture','version':'1','source':'fixture'}]
    await ops.complete_event(db,expired,new_findings,[],None,osa.evaluate_saved_policy)
    assert await db.fetchval('SELECT result_id FROM image_results WHERE digest=$1',digest) != historical_result
    assert json.loads(await db.fetchval('SELECT findings FROM image_result_versions WHERE id=$1',historical_result)) == []
    await db.close()
    print('PASS digest reuse, unknown/expired rescans, concurrency, ingress/tag UUID replay, auth, retention, immutable evidence, expired-worker recovery and stale-worker fencing')


asyncio.run(main())
