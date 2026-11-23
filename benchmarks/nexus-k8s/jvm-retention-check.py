"""Own PG only: bounded cleanup, independent ages, FK and active-work protection."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,'/test/prototypes')


async def main():
    import asyncpg
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    import jvm_retention as retention
    for _ in range(60):
        try:
            conn=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
            break
        except (OSError,asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    other=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
    fixture=json.loads(Path('/test/ingress-runs/jvm-process-20261121-a/result.json').read_text())
    inventory=fixture['real_inventory'];digest=fixture['real_war_digest']
    evaluation=json.loads(Path('/test/ingress-runs/jvm-feeds-20261121-b/result.json').read_text())['real_evaluation']
    source='https://api.osv.dev/v1/query'
    try:
        await conn.execute(inventories.SCHEMA);await conn.execute(snapshots.SCHEMA);await conn.execute(retention.SCHEMA)
        for revision in ('fresh','referenced','old','active','unreferenced'):
            await inventories.save(conn,digest,revision,inventory)
        ids={name:uuid.uuid4() for name in ('fresh','referenced','old','active')}
        for revision,identity in ids.items():
            sha=inventories.validate(digest,revision,inventory)[1]
            await snapshots.save(conn,identity,digest,revision,sha,source,evaluation)
        await conn.execute("UPDATE jvm_inventory_results_proto SET created_at=now()-interval '100 days' WHERE parser_revision<>'fresh'")
        await conn.execute("UPDATE jvm_feed_evaluations_proto SET created_at=now()-interval '100 days' WHERE parser_revision IN ('old','active')")
        assert (await retention.cleanup(conn,enabled=False))['state']=='disabled'
        assert await conn.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==4
        for kwargs in ({'batch':0},{'batch':1001},{'inventory_days':0},{'snapshot_days':True}):
            try:
                await retention.cleanup(conn,**kwargs)
            except ValueError:
                pass
            else:
                raise AssertionError('Invalid config accepted')
        async with other.transaction():
            await other.execute("SELECT pg_advisory_xact_lock(hashtextextended('osa:jvm-retention-proto',0))")
            assert (await retention.cleanup(conn))['state']=='busy'
        before=await snapshots.load(conn,ids['referenced'])
        async with other.transaction():
            await other.fetchval('SELECT id FROM jvm_feed_evaluations_proto WHERE id=$1 FOR UPDATE',ids['old'])
            try:
                async with conn.transaction():
                    skipped=await retention.cleanup(conn)
                    assert skipped['snapshots']==1
                    assert await snapshots.load(conn,ids['old']) is not None
                    raise RuntimeError('Expected cleanup rollback')
            except RuntimeError as error:
                assert str(error)=='Expected cleanup rollback'
        assert await conn.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==4
        assert await conn.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==5
        async with other.transaction():
            await other.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-evaluation-proto:'+str(ids['active']))
            await other.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-inventory-proto:'+digest+':unreferenced')
            first=await retention.cleanup(conn,enabled=False,manual=True)
            assert first['snapshots']==1 and first['inventories']==1
            assert first['protected_snapshots']==first['protected_inventories']==1
            assert await snapshots.load(conn,ids['old']) is None
            assert await snapshots.load(conn,ids['active']) is not None
            assert await inventories.load(conn,digest,'unreferenced') is not None
        second=await retention.cleanup(conn)
        assert second['snapshots']==1 and second['inventories']==2
        assert await snapshots.load(conn,ids['referenced'])==before
        assert await inventories.load(conn,digest,'referenced')==inventory
        assert await inventories.load(conn,digest,'fresh')==inventory
        assert (await retention.cleanup(conn))['snapshots']==0
        # Batches are bounded and repeated calls drain a backlog without exceeding caps.
        for number in range(5):
            revision='backlog-'+str(number)
            await inventories.save(conn,digest,revision,inventory)
            await snapshots.save(conn,uuid.uuid4(),digest,revision,inventories.validate(digest,revision,inventory)[1],source,evaluation)
        await conn.execute("UPDATE jvm_inventory_results_proto SET created_at=now()-interval '100 days' WHERE parser_revision LIKE 'backlog-%'")
        await conn.execute("UPDATE jvm_feed_evaluations_proto SET created_at=now()-interval '100 days' WHERE parser_revision LIKE 'backlog-%'")
        batches=[await retention.cleanup(conn,batch=2) for _ in range(3)]
        assert sum(row['snapshots'] for row in batches)==sum(row['inventories'] for row in batches)==5
        assert all(row['snapshots']<=2 and row['inventories']<=2 for row in batches)
        assert await snapshots.load(conn,ids['referenced'])==before
        assert await conn.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==2
        assert await conn.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==2
        print(json.dumps({'pass':True,'first_cleanup':first,'second_cleanup':second,'backlog_batches':batches,
              'independent_ages_and_fresh_references':True,'disabled_manual_busy':True,'invalid_config_refused':True,
              'active_work_preserved_then_removed':True,'history_and_unknown_preserved':True,
              'row_locked_snapshot_skipped':True,'cleanup_rollback_atomic':True,
              'remaining_inventories':2,'remaining_snapshots':2,'scope':'Disposable PG only; prior real WAR/OSV evidence, no network/live settings or GUI'}))
    finally:
        await conn.close();await other.close()


asyncio.run(main())
