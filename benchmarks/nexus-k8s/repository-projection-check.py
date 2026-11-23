"""Disposable-only narrow projection prototype; synthetic SQL events, no Nexus/scanners."""
import asyncio,json,time,uuid
from pathlib import Path
import asyncpg,osa

N=1000000
PROJECTED="""WITH observations AS (
 SELECT repository,scan_id,count(*) AS downloads,max(date) AS last,
 bool_or(nexus_path) AS nexus_path,bool_or(registry_path) AS registry_path
 FROM repository_event_projection_proto GROUP BY repository,scan_id)
 SELECT o.repository AS name,s.kind,s.source,s.subject,o.downloads,o.last,o.nexus_path,o.registry_path
 FROM observations o JOIN scans s ON s.id=o.scan_id"""

async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=10,command_timeout=240)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        # Hardcoded local disposable DB only; allow a failed fixture run to restart.
        await db.execute('TRUNCATE scans RESTART IDENTITY CASCADE')
        await db.execute("""INSERT INTO scans(kind,source,subject,version)
         SELECT 'image','docker.io','library/projection-fixture-'||i,'sha256:'||lpad(to_hex(i),64,'0') FROM generate_series(1,256) i""")
        async def insert_range(first,last):
            await db.execute("""INSERT INTO events(scan_id,date,repository,reference,phase,success,observation_id)
             SELECT 1+(i%256),timestamptz '2026-11-21 00:00:00+00'+i*interval '1 microsecond','repo-'||(i%5),
              CASE WHEN i%3=0 THEN '/repository/repo-'||(i%5)||'/'||repeat('fixture-path/',12)||i
                   WHEN i%3=1 THEN '/v2/library/fixture/manifests/sha256:'||repeat('a',64)||i
                   ELSE '/maven/'||repeat('fixture-path/',12)||i END,
              'done',true,lpad(to_hex(i),32,'0')::uuid FROM generate_series($1::int,$2::int) i""",first,last)
        async def exact():
            async with db.acquire() as c,c.transaction(isolation='repeatable_read',readonly=True):
                source=await c.fetch(osa.REPOSITORY_OBSERVATIONS_SQL)
                projected=await c.fetch(PROJECTED)
                key=lambda row:(row['name'],row['subject'])
                assert sorted([dict(r) for r in source],key=key)==sorted([dict(r) for r in projected],key=key)
                assert await c.fetchval('SELECT count(*) FROM events')==await c.fetchval('SELECT count(*) FROM repository_event_projection_proto')
                return sorted([dict(r) for r in source],key=key)
        await insert_range(1,20)
        sql=Path(__file__).with_name('prototypes').joinpath('repository-projection.sql').read_text()
        await db.execute(sql);await exact();await db.execute(sql);await exact()
        started=time.monotonic();await insert_range(21,N);insert_seconds=time.monotonic()-started
        await db.execute('ANALYZE events');await db.execute('ANALYZE repository_event_projection_proto')
        await exact()
        measurements=[]
        for name,query in [('baseline',osa.REPOSITORY_OBSERVATIONS_SQL),('projection',PROJECTED),('projection',PROJECTED),('baseline',osa.REPOSITORY_OBSERVATIONS_SQL)]:
            p=json.loads(await db.fetchval('EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) '+query))[0];root=p['Plan']
            measurements.append({'query':name,'execution_ms':p['Execution Time'],'actual_rows':root['Actual Rows'],
                'buffer_blocks':root.get('Shared Hit Blocks',0)+root.get('Shared Read Blocks',0)})
        sizes=dict(await db.fetchrow("""SELECT pg_relation_size('events') AS events_heap_bytes,
             pg_relation_size('repository_event_projection_proto') AS projection_heap_bytes,
             pg_total_relation_size('repository_event_projection_proto') AS projection_total_bytes"""))
        before=await exact()
        await db.execute("""INSERT INTO events(scan_id,repository,reference,observation_id)
            SELECT scan_id,repository,reference,observation_id FROM events ORDER BY id LIMIT 100 ON CONFLICT(observation_id) DO NOTHING""")
        assert await exact()==before
        tids=await db.fetch('SELECT event_id,ctid::text FROM repository_event_projection_proto WHERE event_id<=1000 ORDER BY event_id')
        await db.execute("UPDATE events SET phase='processing',worker='fixture',attempts=1 WHERE id<=1000")
        assert await db.fetch('SELECT event_id,ctid::text FROM repository_event_projection_proto WHERE event_id<=1000 ORDER BY event_id')==tids
        await exact()
        async with db.acquire() as c:
            try:
                async with c.transaction():
                    await c.execute("INSERT INTO events(scan_id,repository,reference) VALUES(1,'rollback','/v2/rollback')")
                    await c.execute("UPDATE events SET repository='rollback' WHERE id=2")
                    await c.execute('DELETE FROM events WHERE id=3')
                    raise RuntimeError('Expected rollback')
            except RuntimeError:pass
        assert await exact()==before
        async def writer(worker):
            await db.execute("""INSERT INTO events(scan_id,repository,reference,phase,success,observation_id)
             SELECT 1+(g%256),'parallel-shared','/v2/fixture/manifests/latest','done',true,
             ('f'||lpad(to_hex($1::int*1000+g),31,'0'))::uuid FROM generate_series(1,100) g""",worker)
        await asyncio.gather(*(writer(i) for i in range(8)));await exact()
        async with db.acquire() as reader,db.acquire() as writer_conn:
            async with reader.transaction(isolation='repeatable_read',readonly=True):
                count=await reader.fetchval('SELECT count(*) FROM events')
                async with writer_conn.transaction():
                    await writer_conn.execute("INSERT INTO events(scan_id,repository,reference) VALUES(1,'snapshot','/v2/snapshot')")
                    await writer_conn.execute('DELETE FROM events WHERE id>10000 AND id<=10010')
                    await writer_conn.execute("UPDATE events SET reference='/repository/changed/path' WHERE id>10010 AND id<=10020")
                assert await reader.fetchval('SELECT count(*) FROM events')==count
                assert await reader.fetchval('SELECT count(*) FROM repository_event_projection_proto')==count
                key=lambda row:(row['name'],row['subject'])
                old_source=await reader.fetch(osa.REPOSITORY_OBSERVATIONS_SQL);old_projection=await reader.fetch(PROJECTED)
                assert sorted([dict(r) for r in old_source],key=key)==sorted([dict(r) for r in old_projection],key=key)
        await exact()
        await db.execute("UPDATE events SET repository='moved',scan_id=256,date=date+interval '1 day',reference='/repository/moved/new' WHERE id BETWEEN 10 AND 200")
        await exact()
        await db.execute("UPDATE events SET id=DEFAULT,repository='id-moved',reference='/repository/id-moved/new' WHERE id=5")
        await exact()
        await db.execute("DELETE FROM events WHERE phase='done' AND id>900000 AND id<=901000")
        await exact()
        await db.execute('TRUNCATE events CASCADE');assert await exact()==[]
        result={'pass':True,'prototype_only':True,'synthetic_events':N,'real_downloads':0,'insert_with_projection_seconds':round(insert_seconds,3),
            'measurements':measurements,'sizes':sizes,'backfill_idempotent':True,'duplicate_delivery':True,'phase_updates_no_projection_rewrite':True,
            'rollback':True,'concurrent_writers':8,'repeatable_read_consistency':True,'coordinate_and_id_updates':True,'retention_delete':True,'truncate':True}
        print(json.dumps(result))
    finally:await db.close()

asyncio.run(main())
