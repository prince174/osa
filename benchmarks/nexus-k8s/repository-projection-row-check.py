"""Run after the million-row prototype test, in the same disposable DB only."""
import asyncio,json
import asyncpg

async def main():
    db=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
    try:
        assert await db.fetchval('SELECT count(*) FROM events')==0
        tx=db.transaction();await tx.start()
        try:
            await db.execute("""INSERT INTO events(scan_id,repository,reference,phase)
             SELECT 1,'row-'||g,CASE WHEN g%2=0 THEN '/v2/fixture/manifests/latest' ELSE '/repository/row-'||g||'/artifact' END,'done'
             FROM generate_series(1,32) g""")
            async def check():
                mismatch=await db.fetchval("""SELECT count(*) FROM events e FULL JOIN repository_event_projection_proto p ON p.event_id=e.id
                 WHERE e.id IS NULL OR p.event_id IS NULL OR
                  ROW(e.repository,e.scan_id,e.date,starts_with(e.reference,'/repository/'||e.repository||'/'),starts_with(e.reference,'/v2/'))
                  IS DISTINCT FROM ROW(p.repository,p.scan_id,p.date,p.nexus_path,p.registry_path)""")
                assert mismatch==0,mismatch
            await check()
            tids=await db.fetch('SELECT event_id,ctid::text FROM repository_event_projection_proto ORDER BY event_id')
            await db.execute("UPDATE events SET phase='processing',worker='phase-fixture'")
            assert await db.fetch('SELECT event_id,ctid::text FROM repository_event_projection_proto ORDER BY event_id')==tids
            for mutation in ("reference='/repository/'||repository||'/rewritten'","date=date+interval '1 day'","scan_id=2","repository='changed'"):
                await db.execute('UPDATE events SET '+mutation);await check()
            await db.execute('UPDATE events SET id=DEFAULT WHERE id=(SELECT min(id) FROM events)');await check()
            await db.execute('DELETE FROM events WHERE id%2=0');await check()
            await db.execute('TRUNCATE events CASCADE');await check()
        finally:await tx.rollback()
        assert await db.fetchval('SELECT count(*) FROM events')==await db.fetchval('SELECT count(*) FROM repository_event_projection_proto')==0
        print(json.dumps({'pass':True,'synthetic_rows':32,'per_row_equality':True,'reference_date_scan_repository_id_mutations':True,
            'phase_update_no_rewrite':True,'delete_and_truncate':True,'rollback_clean':True}))
    finally:await db.close()

asyncio.run(main())
