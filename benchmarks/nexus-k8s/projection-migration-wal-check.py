"""Disposable-only projection migration lock, durable HTTP intake, replay and removal."""
import asyncio,json,os,tempfile,time,uuid
from pathlib import Path
import aiohttp,asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa,ingress,durable_spool

async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=4,command_timeout=3)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    blocker=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=30)
    tasks=[]
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        scan=await db.fetchval("INSERT INTO scans(kind,source,subject,version) VALUES('image','docker.io','library/seed',$1) RETURNING id",'sha256:'+'a'*64)
        await db.execute("""INSERT INTO events(scan_id,repository,reference,phase,success)
             SELECT $1,'seed','/v2/seed/manifests/latest','done',true FROM generate_series(1,10000)""",scan)
        sql=Path(__file__).with_name('prototypes').joinpath('repository-projection.sql').read_text()
        body=sql.split('\nBEGIN;\n',1)[1].rsplit('\nCOMMIT;',1)[0]
        os.environ['OSA_ADMIN_TOKEN']='migration-admin-'+'x'*40;os.environ['OSA_INGRESS_TOKEN']='migration-ingress-'+'y'*40
        keys=[uuid.uuid4() for _ in range(1000)]
        with tempfile.TemporaryDirectory() as directory:
            journal=durable_spool.Journal('ingress','migration-fixture',Path(directory)/'ingress-fixture.sqlite3')
            writer=durable_spool.BatchWriter(journal);tasks.append(asyncio.create_task(writer.run()))
            async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session,writer))) as client:
                async def register(key):
                    headers={'Authorization':'Bearer '+os.environ['OSA_INGRESS_TOKEN'],'X-OSA-Method':'GET','X-OSA-Kind':'maven',
                        'X-OSA-Source':'https://repo.maven.apache.org/maven2','X-OSA-Repository':'fixture-maven','X-OSA-Request-ID':key.hex,
                        'X-OSA-URI':'/repository/fixture-maven/org/example/locked/1.0.0/locked-1.0.0.jar?osa_run=migration-fixture'}
                    async with client.post('/api/downloads',headers=headers) as response:assert response.status==204
                lock_start=time.monotonic()
                async with blocker.transaction():
                    started=time.monotonic();await blocker.execute(body);backfill_seconds=time.monotonic()-started
                    tasks.extend(asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy)) for _ in range(2))
                    started=time.monotonic();await asyncio.gather(*(register(k) for k in keys+keys));ack_seconds=time.monotonic()-started
                    assert journal.count()==2000
                    assert await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=ANY($1::uuid[])',keys)==0
                    assert not await durable_spool.flush(journal,.2)
                    saved=journal.peek(3000)
                    await asyncio.sleep(3.2) # Exceeds drainer command_timeout while the migration holds the lock.
                    assert journal.count()==2000
                lock_seconds=time.monotonic()-lock_start
                assert await durable_spool.flush(journal,30)
                async def proof():
                    count=await db.fetchval('SELECT count(*) FROM download_attempts WHERE id=ANY($1::uuid[])',keys)
                    events=await db.fetchval('SELECT count(*) FROM events WHERE observation_id=ANY($1::uuid[])',keys)
                    states=await db.fetchval("SELECT count(*) FROM states s JOIN events e ON e.id=s.event_id WHERE e.observation_id=ANY($1::uuid[]) AND s.state='stored'",keys)
                    mismatch=await db.fetchval("""SELECT count(*) FROM events e FULL JOIN repository_event_projection_proto p ON p.event_id=e.id
                     WHERE e.id IS NULL OR p.event_id IS NULL OR ROW(e.repository,e.scan_id,e.date,starts_with(e.reference,'/repository/'||e.repository||'/'),starts_with(e.reference,'/v2/'))
                     IS DISTINCT FROM ROW(p.repository,p.scan_id,p.date,p.nexus_path,p.registry_path)""")
                    assert count==events==states==1000 and mismatch==0,(count,events,states,mismatch)
                    return count
                await proof()
                journal.put_many([payload for _,_,payload in saved]) # Simulated committed delivery without durable acknowledgement.
                assert await durable_spool.flush(journal,30);await proof()
                for task in tasks[1:]:task.cancel()
                await asyncio.gather(*tasks[1:],return_exceptions=True);tasks=tasks[:1]
                try:
                    async with blocker.transaction():
                        await blocker.execute(body)
                        raise RuntimeError('Expected migration rollback')
                except RuntimeError:pass
                await proof()
                async with blocker.transaction():
                    for action in ('insert','delete','update','truncate'):
                        await blocker.execute('DROP TRIGGER repository_projection_'+action+'_proto ON events')
                    await blocker.execute('DROP TABLE repository_event_projection_proto')
                assert await db.fetchval('SELECT count(*) FROM events')==11000
                assert await db.fetchval("SELECT to_regclass('repository_event_projection_proto')") is None
                tasks.append(asyncio.create_task(ingress.record(db,journal,osa.evaluate_saved_policy)))
                extra=[uuid.uuid4() for _ in range(100)]
                await asyncio.gather(*(register(k) for k in extra));assert await durable_spool.flush(journal,30)
                assert await db.fetchval('SELECT count(*) FROM events WHERE observation_id=ANY($1::uuid[])',extra)==100
                assert await db.fetchval('SELECT count(*) FROM events')==11100
                result={'pass':True,'prototype_only':True,'synthetic_seed_events':10000,'real_downloads':0,'http_registration_responses':2100,
                    'unique_attempts':1100,'wal_records_while_locked':2000,'db_attempts_committed_while_locked':0,
                    'registration_batch_seconds':round(ack_seconds,3),'backfill_10000_seconds':round(backfill_seconds,3),'writer_lock_seconds':round(lock_seconds,3),
                    'concurrent_drainers':2,'commit_ack_replay_records':len(saved),'missing':0,'duplicate_events_or_stored_states':0,
                    'projection_row_equality':True,'migration_rollback':True,'projection_removal_preserves_source':True,'post_removal_intake':100,'pending_wal':journal.count()}
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True);tasks=[];journal.close()
        print(json.dumps(result))
    finally:
        for task in tasks:task.cancel()
        if tasks:await asyncio.gather(*tasks,return_exceptions=True)
        await blocker.close();await db.close()

asyncio.run(main())
