"""Disposable PG + real aiohttp requests, prior real WAR/OSV snapshots only."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,'/test/prototypes')


async def main():
    import asyncpg
    from aiohttp.test_utils import TestClient,TestServer
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    import jvm_report_api
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2)
            break
        except (OSError,asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    token='test-only-jvm-api-'+'x'*40
    client=None
    try:
        await db.execute(inventories.SCHEMA);await db.execute(snapshots.SCHEMA)
        original=json.loads(Path('/test/ingress-runs/jvm-process-20261121-a/result.json').read_text())
        evaluation=json.loads(Path('/test/ingress-runs/jvm-feeds-20261121-b/result.json').read_text())['real_evaluation']
        inventory=original['real_inventory'];digest=original['real_war_digest'];revision='api-fixture-v1'
        identity=uuid.uuid4()
        async with db.acquire() as connection:
            stored=await inventories.save(connection,digest,revision,inventory)
            await snapshots.save(connection,identity,digest,revision,stored['payload_sha256'],'https://api.osv.dev/v1/query',evaluation)
        client=TestClient(TestServer(jvm_report_api.app(db,token)));await client.start_server()
        path='/api/jvm/reports/'+str(identity);headers={'Authorization':'Bearer '+token}
        for denied in ({},{'Authorization':'Bearer wrong'}):
            response=await client.get(path,headers=denied)
            assert response.status==401 and response.headers['Cache-Control']=='no-store'
            assert await response.json()=={'error':'unauthorized'}
        response=await client.get('/api/jvm/reports/not-a-uuid')
        assert response.status==401  # Authentication happens before parsing/existence checks.
        response=await client.get(path,headers=headers);assert response.status==200
        report=await response.json();assert report['mode']=='observation'
        assert report['historical_snapshot'] and not report['freshness_checked'] and not report['usable_as_safety_decision']
        assert report['snapshot']['evaluation']==evaluation
        assert report['snapshot']['evaluation']['status']=='partial'
        assert report['snapshot']['evaluation']['evaluated_purls']==67 and report['snapshot']['evaluation']['finding_count']==16
        assert len(report['snapshot']['evaluation']['unknown_archives'])==12
        assert response.headers['X-Content-Type-Options']=='nosniff' and response.headers['Cache-Control']=='no-store'
        response=await client.get('/api/jvm/reports/not-a-uuid',headers=headers);assert response.status==400
        response=await client.get('/api/jvm/reports/'+str(uuid.uuid4()),headers=headers);assert response.status==404
        # Reading does not refresh cache, alter evidence, or create events.
        assert await db.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==1
        large=copy.deepcopy(evaluation)
        next(p for p in large['packages'] if p['findings'])['findings'][0]['title']='x'*(2*1024*1024)
        large_id=uuid.uuid4()
        async with db.acquire() as connection:
            await snapshots.save(connection,large_id,digest,revision,stored['payload_sha256'],'https://api.osv.dev/v1/query',large)
        response=await client.get('/api/jvm/reports/'+str(large_id),headers=headers)
        assert response.status==413 and (await response.json())['error']=='report_response_limit'
        await db.execute("UPDATE jvm_feed_evaluations_proto SET evaluation=jsonb_set(evaluation,'{finding_count}','999') WHERE id=$1",identity)
        response=await client.get(path,headers=headers);assert response.status==409
        assert (await response.json())['usable_as_safety_decision'] is False
        print(json.dumps({'pass':True,'report':report,'auth_before_parsing':True,'no_store':True,
            'invalid_uuid_400':True,'unknown_uuid_404':True,'corrupt_evidence_409':True,'oversized_report_413':True,'read_only':True,
            'scope':'Standalone API TestServer + own PG; prior real WAR/OSV, no live route/GUI or network feeds'}))
    finally:
        if client is not None:await client.close()
        await db.close()


asyncio.run(main())
