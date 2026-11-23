"""Only the isolated test Alpine digest is artificially aged; run inside osa-proxy."""
import asyncio
import hashlib
import json
import os
import time

import aiohttp
import asyncpg

DIGEST = 'sha256:08001109a7d679fe33b04fa51d681bd40b975d8f5cea8c3ef6c0eccb6a7338ce'
RUN = os.getenv('OSA_EXPIRY_TEST_RUN', 'expiry-live-v5-b')


async def main():
    db = await asyncpg.connect(os.environ['DATABASE_URL'])
    old = await db.fetchrow('SELECT * FROM image_results WHERE digest=$1', DIGEST)
    if not old:
        old = await db.fetchrow('SELECT *,id AS result_id FROM image_result_versions WHERE digest=$1 ORDER BY scanned_at DESC LIMIT 1', DIGEST)
    assert old, 'Cold Alpine control must already have a result'
    evidence = await db.fetchval('SELECT findings::text FROM image_result_versions WHERE id=$1', old['result_id'])
    async with db.transaction():
        await db.execute("UPDATE image_results SET scanned_at=now()-interval '31 days' WHERE digest=$1", DIGEST)
        await db.execute("UPDATE scans SET updated_at=now()-interval '31 days' WHERE kind='image' AND version=$1", DIGEST)
    headers = {'Authorization': 'Bearer '+os.environ['OSA_ADMIN_TOKEN']}
    async with aiohttp.ClientSession() as client:
        async with client.post('http://127.0.0.1:8081/api/retention/cleanup', headers=headers) as response:
            assert response.status == 200, await response.text()
            cleanup = await response.json()
        assert not await db.fetchval('SELECT count(*) FROM image_results WHERE digest=$1', DIGEST)
        retired = await db.fetchrow("SELECT id,state,error FROM scans WHERE kind='image' AND version=$1 LIMIT 1", DIGEST)
        assert retired['state'] == 'error' and 'срок' in retired['error'].lower()
        async with client.get(f"http://127.0.0.1:8081/api/reports/{retired['id']}", headers=headers) as response:
            assert response.status == 200
            report = await response.json()
            assert 'срок' in json.dumps(report, ensure_ascii=False).lower()
        before = await db.fetchval("SELECT count(*) FROM states st JOIN events e ON e.id=st.event_id JOIN scans s ON s.id=e.scan_id WHERE s.version=$1 AND st.state='processing'", DIGEST)
        for number in range(2):
            async with client.get(f'http://172.28.0.3:31551/v2/library/alpine/manifests/{DIGEST}?osa_run={RUN}&osa_attempt={number}') as response:
                body = await response.read()
                assert response.status == 200
                assert 'sha256:'+hashlib.sha256(body).hexdigest() == DIGEST
            deadline = time.monotonic()+180
            while time.monotonic() < deadline:
                run = await db.fetchrow('SELECT * FROM ingress_runs WHERE run_id=$1', RUN)
                if run and run['analyzed'] == number+1:
                    break
                await asyncio.sleep(1)
            else:
                raise AssertionError('Analysis did not settle within 180 seconds')
        current = await db.fetchrow('SELECT * FROM image_results WHERE digest=$1', DIGEST)
        after = await db.fetchval("SELECT count(*) FROM states st JOIN events e ON e.id=st.event_id JOIN scans s ON s.id=e.scan_id WHERE s.version=$1 AND st.state='processing'", DIGEST)
        assert current['result_id'] != old['result_id'] and after-before == 1
        assert await db.fetchval('SELECT findings::text FROM image_result_versions WHERE id=$1', old['result_id']) == evidence
        assert run['registered'] == 2 and run['reused'] == 1 and run['failed'] == 0
        print(json.dumps({'pass': True, 'digest': DIGEST, 'old_result_id': str(old['result_id']),
                          'new_result_id': str(current['result_id']), 'expired_report': dict(retired),
                          'new_real_scans': after-before, 'run': dict(run), 'cleanup': cleanup,
                          'inventory_count': len(json.loads(current['inventory'])),
                          'findings_count': len(json.loads(current['findings'])), 'historical_evidence_unchanged': True}, ensure_ascii=False))
    await db.close()


asyncio.run(main())
