"""Own PG/FULL WAL: malformed schema/JSON/UTF8 survive quarantine before ack."""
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
    import jvm_lease_consumer as consumer
    import jvm_wal_quarantine as quarantine
    for _ in range(60):
        try:pool=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Own PG unavailable')
    await pool.execute(queue.SCHEMA);await pool.execute(quarantine.SCHEMA)
    journal=None
    good={'version':1,'kind':'jvm','request_id':str(uuid.uuid4()),'origin':'http://fixture.invalid','path':'/fixture.jar','digest':'sha256:'+'a'*64,'source':'http://fixture.invalid/query',
        'trusted_ingress':{'origin':'http://fixture.invalid','path':'/repository/fixture.jar','receipt':{'http_status':200,'registration_status':'204','request_id':uuid.uuid4().hex}}}
    class Unavailable:
        @asynccontextmanager
        async def acquire(self):
            raise ConnectionRefusedError('Controlled unavailable pool')
            yield
    try:
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'jobs.sqlite3';journal=durable_spool.Journal('jvm','test',path=path)
            assert journal.conn.execute('PRAGMA synchronous').fetchone()[0]==2
            ids=journal.put_many([{'kind':'wrong'},{'corrupt':'JSON'},{'corrupt':'UTF8'},good])
            with journal.conn:
                journal.conn.execute('UPDATE outbox SET payload=? WHERE id=?',('{"broken":',ids[1]))
                journal.conn.execute('UPDATE outbox SET payload=? WHERE id=?',(b'\xff\xfe',ids[2]))
            try:await consumer.accept(journal,pool,enabled=True)
            except ValueError:pass
            else:raise AssertionError('Default gate unexpectedly quarantined')
            try:await consumer.accept(journal,Unavailable(),enabled=True,quarantine_invalid=True)
            except ConnectionRefusedError:pass
            else:raise AssertionError('DB failure swallowed')
            assert journal.count()==4 and await pool.fetchval('SELECT count(*) FROM jvm_wal_quarantine_proto')==0
            async def lost_ack():raise RuntimeError('Expected postcommit lost ack')
            try:await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True,after_commit=lost_ack)
            except RuntimeError as error:assert str(error)=='Expected postcommit lost ack'
            else:raise AssertionError('Ack hook ignored')
            assert journal.count()==4 and await pool.fetchval('SELECT count(*) FROM jvm_wal_quarantine_proto')==1
            async with pool.acquire() as conn:first=await quarantine.load(conn,ids[0])
            journal.close();journal=durable_spool.Journal('jvm','test',path=path)
            replay=await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True)
            assert replay=={'state':'quarantined','inserted':False}
            for _ in range(2):assert (await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True))['state']=='quarantined'
            assert (await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True))['state']=='stored'
            assert journal.count()==0 and await pool.fetchval('SELECT count(*) FROM jvm_jobs_proto')==1
            assert await pool.fetchval('SELECT count(*) FROM jvm_wal_quarantine_proto')==3
            async with pool.acquire() as conn:
                assert await quarantine.load(conn,ids[0])==first
                raw_json=await quarantine.load(conn,ids[1]);raw_utf8=await quarantine.load(conn,ids[2])
            assert raw_json['payload']==b'{"broken":' and raw_utf8['payload']==b'\xff\xfe'
            assert raw_json['reason']==raw_utf8['reason']=='invalid_job_json'
            # Conflicting reuse of an outbox ID must retain both original PG evidence and pending WAL.
            with journal.conn:journal.conn.execute('INSERT INTO outbox(id,created,payload) VALUES(?,?,?)',(ids[0],first['original_created'],'different malformed data'))
            try:await consumer.accept(journal,pool,enabled=True,quarantine_invalid=True)
            except ValueError:pass
            else:raise AssertionError('Conflicting forensic evidence overwritten')
            assert journal.count()==1
            async with pool.acquire() as conn:assert await quarantine.load(conn,ids[0])==first
            await pool.execute('UPDATE jvm_wal_quarantine_proto SET payload=$2 WHERE wal_id=$1',ids[1],b'tampered')
            async with pool.acquire() as conn:
                try:await quarantine.load(conn,ids[1])
                except ValueError:pass
                else:raise AssertionError('Corrupt quarantine accepted')
            journal.close();journal=None
        print(json.dumps({'pass':True,'quarantine_gate_default_off':True,'db_failure_preserves_wal':True,'commit_before_ack':True,
            'lost_ack_replay_once':True,'raw_json_and_utf8_bytes_preserved':True,'later_valid_job_stored':True,'quarantine_rows':3,
            'normal_flow_wal_pending':0,'conflicting_identity_retained_pending':1,'tamper_detected':True,
            'scope':'Own PG + temporary FULL WAL; synthetic malformed envelopes, no scans/live producer/API'}))
    finally:
        if journal is not None:journal.close()
        await pool.close()


asyncio.run(main())
