"""Own PG: ACK crash windows pin evidence; retention preview never deletes data."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import sys
import tempfile
import uuid
sys.path[:0]=['/test/prototypes','/app']


async def main():
    import asyncpg,durable_spool
    import jvm_job_queue as queue
    import jvm_wal_quarantine as quarantine
    import jvm_lease_consumer as consumer
    for _ in range(60):
        try:pool=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PG unavailable')
    await pool.execute(queue.SCHEMA);await pool.execute(quarantine.SCHEMA)
    class SwitchPool:
        failed=False
        @asynccontextmanager
        async def acquire(self):
            if self.failed:raise ConnectionRefusedError('Controlled failure after local WAL ack')
            async with pool.acquire() as connection:yield connection
    switched=SwitchPool();journal=None
    try:
        with tempfile.TemporaryDirectory() as temp:
            journal=durable_spool.Journal('jvm','test',path=Path(temp)/'jobs.sqlite3')
            first=journal.put_many([{'invalid':'first'}])[0]
            async def crash():raise RuntimeError('Expected crash after SQLite ack before PG watermark')
            try:await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True,record_quarantine_ack=True,after_ack=crash)
            except RuntimeError as error:assert 'Expected crash' in str(error)
            else:raise AssertionError('Crash hook ignored')
            assert journal.count()==0
            async with pool.acquire() as conn:assert (await quarantine.load(conn,first))['wal_acked_at'] is None
            second=journal.put_many([{'invalid':'second'}])[0]
            result=await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True,record_quarantine_ack=True)
            assert result['ack_recorded'] and journal.count()==0
            await pool.execute("UPDATE jvm_wal_quarantine_proto SET recorded_at=now()-interval '100 days'")
            async with pool.acquire() as conn:assert await quarantine.retention_candidates(conn)==[]
            await pool.execute("UPDATE jvm_wal_quarantine_proto SET wal_acked_at=now()-interval '100 days' WHERE wal_id=$1",second)
            async with pool.acquire() as conn:assert await quarantine.retention_candidates(conn)==[second]
            third=journal.put_many([{'invalid':'third'}])[0]
            async def disconnect():switched.failed=True
            result=await consumer.accept(journal,switched,enabled=True,quarantine_invalid=True,record_quarantine_ack=True,after_ack=disconnect)
            assert result['ack_recorded'] is False and journal.count()==0
            switched.failed=False
            async with pool.acquire() as conn:
                saved=await quarantine.load(conn,third);assert saved['wal_acked_at'] is None
                assert await quarantine.retention_candidates(conn)==[second]
                # Test orchestrator independently knows this local WAL no longer holds the ID.
                assert journal.conn.execute('SELECT count(*) FROM outbox WHERE id=?',(third,)).fetchone()[0]==0
                assert await quarantine.record_ack(conn,third,saved['payload_sha256'])
                stamped=await quarantine.load(conn,third)
                assert not await quarantine.record_ack(conn,third,saved['payload_sha256'])
                assert (await quarantine.load(conn,third))['wal_acked_at']==stamped['wal_acked_at']
                try:await quarantine.record_ack(conn,first,'0'*64)
                except ValueError:pass
                else:raise AssertionError('Wrong ack fingerprint accepted')
                assert (await quarantine.load(conn,first))['wal_acked_at'] is None
                assert await quarantine.retention_candidates(conn)==[second]
                old=await quarantine.load(conn,second)
                assert not await quarantine.save(conn,second,old['original_created'],old['payload'],old['reason'])
                assert (await quarantine.load(conn,second))['wal_acked_at'] is None
                assert await quarantine.retention_candidates(conn)==[]
                for params in ({'days':0},{'days':True},{'batch':1001}):
                    try:await quarantine.retention_candidates(conn,**params)
                    except ValueError:pass
                    else:raise AssertionError('Invalid retention preview accepted')
            assert await pool.fetchval('SELECT count(*) FROM jvm_wal_quarantine_proto')==3
            journal.close();journal=None
        print(json.dumps({'pass':True,'crash_window_pins_evidence':True,'db_failure_after_ack_pins_evidence':True,
            'retention_age_starts_at_ack':True,'verified_retry_idempotent':True,'wrong_fingerprint_refused':True,
            'reobserved_wal_repins_old_ack':True,'quarantine_rows':3,'eligible_preview_before_reobserve':1,'eligible_preview_after_reobserve':0,'deleted_rows':0,
            'scope':'Own PG/FULL WAL synthetic envelopes; callback/pool fault injection, read-only retention preview, no cleanup/live producer'}))
    finally:
        if journal is not None:journal.close()
        await pool.close()


asyncio.run(main())
