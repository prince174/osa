"""Own PG/TestServer: bounded operator pages/ACK status without exposing raw evidence."""
import asyncio
import base64
from datetime import datetime,timezone
import json
import sys
sys.path.insert(0,'/test/prototypes')


async def main():
    import asyncpg
    from aiohttp.test_utils import TestClient,TestServer
    import jvm_wal_quarantine as quarantine
    import jvm_report_api
    for _ in range(60):
        try:pool=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PG unavailable')
    client=None;secret='synthetic-sensitive-value-not-for-api'
    try:
        await pool.execute(quarantine.SCHEMA)
        raw=json.dumps({'password':secret}).encode()
        async with pool.acquire() as conn:
            for number in range(205):
                identity=f'wal-{number:03d}'
                await quarantine.save(conn,identity,'original-fixture-time',raw,'invalid_job_or_identity')
                if number%2:await quarantine.record_ack(conn,identity,(await quarantine.load(conn,identity))['payload_sha256'])
        await pool.execute('UPDATE jvm_wal_quarantine_proto SET recorded_at=$1',datetime(2020,1,1,tzinfo=timezone.utc))
        token='test-only-quarantine-review-'+'x'*40;headers={'Authorization':'Bearer '+token}
        client=TestClient(TestServer(jvm_report_api.app(pool,token,review_quarantine=True)));await client.start_server()
        response=await client.get('/api/jvm/quarantine?limit=bad');assert response.status==401
        malformed=base64.urlsafe_b64encode(json.dumps({'2020-01-01T00:00:00+00:00':'ignored','wal-000':'ignored'}).encode()).decode()
        response=await client.get('/api/jvm/quarantine',params={'before':malformed},headers=headers)
        assert response.status==400
        for path in ('/api/jvm/quarantine?limit=101','/api/jvm/quarantine?limit=0','/api/jvm/quarantine?before=bad'):
            response=await client.get(path,headers=headers);assert response.status==400
        seen=[];before=None
        while True:
            response=await client.get('/api/jvm/quarantine',params={**{'limit':'17'},**({'before':before} if before else {})},headers=headers)
            text=await response.text();assert response.status==200 and secret not in text
            assert response.headers['Cache-Control']=='no-store'
            page=json.loads(text);assert len(page['items'])<=17
            assert all(not item['payload_exposed'] and not item['integrity_checked'] for item in page['items'])
            seen.extend(item['wal_id'] for item in page['items'])
            if before is None:
                assert page['items'][0]['ack_state']=='unknown' and page['items'][1]['ack_state']=='confirmed'
                async with pool.acquire() as conn:await quarantine.save(conn,'newer','now',raw,'invalid_job_json')
                await pool.execute('DELETE FROM jvm_wal_quarantine_proto WHERE wal_id=$1',page['items'][-1]['wal_id'])
            before=page['next_cursor']
            if before is None:break
        assert len(seen)==len(set(seen))==205 and set(seen)=={f'wal-{n:03d}' for n in range(205)}
        response=await client.get('/api/jvm/quarantine/review?id=wal-000',headers=headers)
        text=await response.text();assert response.status==200 and secret not in text
        item=json.loads(text)['item'];assert item['ack_state']=='unknown' and item['integrity_checked'] and item['integrity_status']=='verified'
        async with pool.acquire() as conn:await quarantine.save(conn,'large','now',b'x'*(256*1024+1),'invalid_job_json')
        response=await client.get('/api/jvm/quarantine/review?id=large',headers=headers)
        item=(await response.json())['item'];assert response.status==200 and not item['integrity_checked'] and item['integrity_status']=='not_checked_size_limit'
        await pool.execute('UPDATE jvm_wal_quarantine_proto SET payload=$2 WHERE wal_id=$1','wal-005',b'tampered')
        response=await client.get('/api/jvm/quarantine/review?id=wal-005',headers=headers);assert response.status==409
        response=await client.get('/api/jvm/quarantine/review?id=missing',headers=headers);assert response.status==404
        response=await client.post('/api/jvm/quarantine',headers=headers);assert response.status==405 and response.headers['Cache-Control']=='no-store'
        print(json.dumps({'pass':True,'auth_before_arguments':True,'page_bound':100,'205_tied_records_no_duplicates_or_gaps':True,
            'insert_and_deleted_cursor_boundary':True,'ack_unknown_confirmed_visible':True,'raw_payload_secret_not_exposed':True,
            'small_evidence_verified':True,'large_evidence_explicitly_unchecked':True,'corruption_409':True,'read_only_405':True,
            'scope':'Own PG/TestServer, synthetic records/secret; no raw review API, redrive, deletion or live routes'}))
    finally:
        if client is not None:await client.close()
        await pool.close()


asyncio.run(main())
