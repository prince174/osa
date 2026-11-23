"""Own PG only: bounded locked payload purge, tombstones and concurrent old WAL replay."""
import asyncio,json,sys,tempfile
from pathlib import Path
sys.path[:0]=['/test/prototypes','/app']


async def main():
    import asyncpg
    from aiohttp.test_utils import TestClient,TestServer
    import jvm_wal_quarantine as quarantine
    import jvm_quarantine_retention as retention
    import jvm_report_api
    dsn='postgresql://postgres@127.0.0.1/postgres'
    for _ in range(60):
        try:conn=await asyncpg.connect(dsn);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PG unavailable')
    other=await asyncpg.connect(dsn);pool=None;client=None
    async def seed(identity,payload,acked=True,old=True):
        await quarantine.save(conn,identity,'original-fixture',payload,'invalid_job_json')
        if acked:
            await quarantine.record_ack(conn,identity,(await quarantine.load(conn,identity))['payload_sha256'])
            if old:await conn.execute("UPDATE jvm_wal_quarantine_proto SET wal_acked_at=now()-interval '100 days' WHERE wal_id=$1",identity)
    try:
        await conn.execute(quarantine.SCHEMA)
        await seed('pinned',b'pinned',acked=False);await seed('fresh',b'fresh',old=False)
        await seed('expire',b'old');await seed('large',b'x'*2048);await seed('corrupt',b'original')
        await conn.execute('UPDATE jvm_wal_quarantine_proto SET payload=$2 WHERE wal_id=$1','corrupt',b'changed')
        assert (await retention.cleanup(conn))['state']=='disabled'
        for kwargs in ({'days':0},{'batch':1001},{'max_verify_bytes':0}):
            try:await retention.cleanup(conn,**kwargs)
            except ValueError:pass
            else:raise AssertionError('Invalid purge config accepted')
        async with other.transaction():
            await other.execute("SELECT pg_advisory_xact_lock(hashtextextended('osa:jvm-quarantine-retention-proto',0))")
            assert (await retention.cleanup(conn,enabled=True))['state']=='busy'
        async with other.transaction():
            await other.execute("SELECT pg_advisory_xact_lock(hashtextextended('osa:jvm-quarantine-proto:expire',0))")
            skipped=await retention.cleanup(conn,enabled=True,max_verify_bytes=1024)
            assert skipped['purged']==0 and skipped['active_skipped']==1 and skipped['budget_skipped']==1 and skipped['corrupt_skipped']==1
        async def fail():raise RuntimeError('Expected tombstone/payload rollback')
        try:await retention.cleanup(conn,enabled=True,max_verify_bytes=1024,before_delete=fail)
        except RuntimeError as error:assert str(error)=='Expected tombstone/payload rollback'
        else:raise AssertionError('Rollback hook ignored')
        assert await quarantine.load(conn,'expire') is not None and await quarantine.tombstone(conn,'expire') is None
        entered=asyncio.Event();release=asyncio.Event()
        async def pause():entered.set();await release.wait()
        cleaning=asyncio.create_task(retention.cleanup(conn,enabled=True,max_verify_bytes=1024,before_delete=pause))
        await asyncio.wait_for(entered.wait(),5)
        replay=asyncio.create_task(quarantine.save(other,'expire','original-fixture',b'old','invalid_job_json'))
        await asyncio.sleep(.05);assert not replay.done()
        release.set();cleaned=await cleaning;assert cleaned['purged']==1 and not await replay
        assert await quarantine.load(conn,'expire') is None
        marker=await quarantine.tombstone(conn,'expire');assert marker is not None
        assert not await quarantine.record_ack(conn,'expire',marker['payload_sha256'])
        try:await quarantine.save(conn,'expire','original-fixture',b'different','invalid_job_json')
        except ValueError:pass
        else:raise AssertionError('Expired identity reused for different payload')
        pool=await asyncpg.create_pool(dsn,min_size=1,max_size=1);token='test-only-purge-review-'+'x'*40
        client=TestClient(TestServer(jvm_report_api.app(pool,token,review_quarantine=True)));await client.start_server()
        response=await client.get('/api/jvm/quarantine/review?id=expire',headers={'Authorization':'Bearer '+token})
        body=await response.json();assert response.status==410 and body['payload_available'] is False
        assert response.headers['Cache-Control']=='no-store'
        import durable_spool
        import jvm_lease_consumer as consumer
        with tempfile.TemporaryDirectory() as temp:
            journal=durable_spool.Journal('jvm','restore-test',path=Path(temp)/'jobs.sqlite3')
            try:
                with journal.conn:journal.conn.execute('INSERT INTO outbox(id,created,payload) VALUES(?,?,?)',('expire','original-fixture','old'))
                replayed=await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True,record_quarantine_ack=True)
                assert replayed=={'state':'quarantined','inserted':False,'ack_recorded':True} and journal.count()==0
                assert await quarantine.load(conn,'expire') is None
            finally:journal.close()
        for number in range(3):await seed('batch-'+str(number),b'batch')
        await conn.execute("UPDATE jvm_wal_quarantine_proto SET wal_acked_at=now()-interval '200 days' WHERE wal_id LIKE 'batch-%'")
        first=await retention.cleanup(conn,enabled=True,batch=2,max_verify_bytes=1024)
        second=await retention.cleanup(conn,enabled=True,batch=2,max_verify_bytes=1024)
        assert first['purged']==2 and second['purged']==1
        assert await conn.fetchval('SELECT count(*) FROM jvm_wal_tombstones_proto')==4
        assert await conn.fetchval('SELECT count(*) FROM jvm_wal_quarantine_proto')==4
        assert (await quarantine.load(conn,'pinned'))['wal_acked_at'] is None
        assert await quarantine.load(conn,'fresh') is not None and await quarantine.load(conn,'large') is not None
        print(json.dumps({'pass':True,'default_disabled_and_busy':True,'unknown_fresh_active_preserved':True,'corrupt_and_overbudget_preserved':True,
            'tombstone_and_delete_rollback_atomic':True,'concurrent_old_wal_does_not_resurrect_payload':True,
            'expired_identity_conflict_refused':True,'expired_review_410':True,'expired_wal_consumer_ack_without_resurrection':True,'batch_purges':[first['purged'],second['purged']],
            'payloads_purged':4,'metadata_tombstones':4,'payloads_preserved':4,
            'scope':'Own PG/synthetic forensic bytes only; explicit test-enabled purge, no live cleanup or scheduler'}))
    finally:
        if client is not None:await client.close()
        if pool is not None:await pool.close()
        await conn.close();await other.close()


asyncio.run(main())
