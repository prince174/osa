"""Own PG only: immutable receipt linkage, replay/conflicts/rollback/cascade."""
import asyncio
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,'/test/prototypes')


async def main():
    import asyncpg
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    import jvm_ingress_link as links
    for _ in range(60):
        try:
            first=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres');break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PostgreSQL unavailable')
    other=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
    fixture=json.loads(Path('/test/ingress-runs/jvm-nexus-gui-20261121-a/workflow.json').read_text())
    original=json.loads(Path('/test/ingress-runs/jvm-process-20261121-a/result.json').read_text())
    digest=original['real_war_digest'];revision='link-fixture-v1';inventory=original['real_inventory']
    try:
        await first.execute(inventories.SCHEMA);await first.execute(snapshots.SCHEMA);await first.execute(links.SCHEMA)
        stored=await inventories.save(first,digest,revision,inventory)
        ids=[uuid.uuid4() for _ in range(3)]
        for identity in ids:
            await snapshots.save(first,identity,digest,revision,stored['payload_sha256'],'https://api.osv.dev/v1/query',fixture['snapshot']['evaluation'])
        receipt=fixture['download_receipt'];origin='http://fixture.invalid';path='/repository/fixture.war'
        try:
            async with first.transaction():
                await links.save(first,ids[0],digest,origin,path,receipt)
                raise RuntimeError('Expected link rollback')
        except RuntimeError as error:assert str(error)=='Expected link rollback'
        assert await links.load(other,ids[0]) is None
        answers=await asyncio.gather(links.save(first,ids[0],digest,origin,path,receipt),links.save(other,ids[0],digest,origin,path,receipt))
        assert sorted(answers)==[False,True]
        saved=await links.load(first,ids[0]);assert saved['ingress_id']==str(uuid.UUID(receipt['request_id']))
        from aiohttp.test_utils import TestClient,TestServer
        import jvm_report_api
        pool=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=1)
        token='test-only-link-api-'+'x'*40
        client=TestClient(TestServer(jvm_report_api.app(pool,token,linked_ingress=True)))
        await client.start_server()
        try:
            response=await client.get('/api/jvm/reports/'+str(ids[0]),headers={'Authorization':'Bearer '+token})
            body=await response.json();assert response.status==200,(response.status,body)
            assert body['download_registration']==saved
        finally:await client.close();await pool.close()
        assert not await links.save(first,ids[0],digest,origin,path,receipt)
        for identity,expected_digest,expected_path,expected_receipt in [
            (ids[0],digest,'/different.war',receipt),(ids[1],digest,path,receipt),
            (uuid.uuid4(),digest,path,receipt),(ids[1],'sha256:'+'a'*64,path,receipt),
            (ids[1],digest,path,{**receipt,'registration_status':'503'})]:
            try:await links.save(first,identity,expected_digest,origin,expected_path,expected_receipt)
            except ValueError:pass
            else:raise AssertionError('Conflicting/unconfirmed linkage accepted')
        fresh_receipt={**receipt,'request_id':str(uuid.uuid4())}
        await links.save(first,ids[1],digest,origin,path,fresh_receipt)
        await first.execute("UPDATE jvm_ingress_links_proto SET evidence=jsonb_set(evidence,'{path}','\"/tampered.war\"') WHERE request_id=$1",ids[1])
        try:await links.load(first,ids[1])
        except ValueError:pass
        else:raise AssertionError('Corrupt linkage accepted')
        assert await links.load(first,ids[0])==saved
        await first.execute('DELETE FROM jvm_feed_evaluations_proto WHERE id=$1',ids[0])
        assert await links.load(first,ids[0]) is None
        assert await first.fetchval('SELECT count(*) FROM jvm_ingress_links_proto WHERE request_id=$1',ids[0])==0
        assert await inventories.load(first,digest,revision)==inventory
        print(json.dumps({'pass':True,'rollback':True,'parallel_insert_once':True,'uuid_hex_canonicalized':True,
            'immutable_replay':True,'duplicate_ingress_refused':True,'mismatched_missing_unconfirmed_refused':True,
            'corruption_detected':True,'snapshot_delete_cascades_link':True,'inventory_preserved':True,'linked_api_read_only_snapshot':True,
            'scope':'Own PG only; prior observed receipt, synthetic origin/IDs, no new network or live records'}))
    finally:await first.close();await other.close()


asyncio.run(main())
