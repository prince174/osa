"""Disposable-only atomic publication, parallel installers and no automatic rebuild."""
import asyncio,json,time
from pathlib import Path
import asyncpg
import projection_readiness_proto as gate

async def main():
    for _ in range(60):
        try:
            owner=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=15);break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    other=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=15)
    observer=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=15)
    try:
        await owner.execute(Path('/app/schema.sql').read_text())
        scan=await owner.fetchval("INSERT INTO scans(kind,source,subject,version) VALUES('image','docker.io','library/gate-fixture',$1) RETURNING id",'sha256:'+'a'*64)
        await owner.execute("INSERT INTO events(scan_id,repository,reference) SELECT $1,'fixture','/v2/fixture/manifests/latest' FROM generate_series(1,2000)",scan)
        sql=Path(__file__).with_name('prototypes').joinpath('repository-projection.sql').read_text()
        assert not await gate.ready(observer,sql)
        async def fail():raise RuntimeError('Expected publication failure')
        try:await gate.install(owner,sql,fail)
        except RuntimeError as error:assert str(error)=='Expected publication failure'
        else:raise AssertionError('Failure hook did not run')
        assert not await gate.ready(observer,sql)
        assert await observer.fetchval("SELECT to_regclass('public.repository_event_projection_proto')") is None
        assert await observer.fetchval('SELECT count(*) FROM events')==2000
        entered=asyncio.Event();release=asyncio.Event()
        async def pause():entered.set();await release.wait()
        first=asyncio.create_task(gate.install(owner,sql,pause));await asyncio.wait_for(entered.wait(),5)
        second=asyncio.create_task(gate.install(other,sql));await asyncio.sleep(.1)
        assert not second.done() and not await gate.ready(observer,sql)
        release.set();results=await asyncio.gather(first,second)
        assert [r['changed'] for r in results]==[True,False] and await gate.ready(observer,sql)
        async with observer.transaction(isolation='repeatable_read',readonly=True):
            count=await observer.fetchval('SELECT count(*) FROM repository_event_projection_proto');assert count==2000
            started=time.monotonic();again=await asyncio.wait_for(gate.install(owner,sql),2)
            reinstall_seconds=time.monotonic()-started
            assert not again['changed'] and await observer.fetchval('SELECT count(*) FROM repository_event_projection_proto')==count
        different=sql.replace('FROM events;','FROM events;\n-- changed migration artifact',1)
        assert not await gate.ready(observer,different)
        try:await gate.install(owner,different)
        except RuntimeError:pass
        else:raise AssertionError('Changed migration silently rebuilt projection')
        await owner.execute('ALTER TABLE events DISABLE TRIGGER repository_projection_update_proto')
        assert not await gate.ready(observer,sql)
        try:await gate.install(owner,sql)
        except RuntimeError:pass
        else:raise AssertionError('Disabled trigger silently accepted')
        await owner.execute('ALTER TABLE events ENABLE TRIGGER repository_projection_update_proto')
        assert await gate.ready(observer,sql)
        definition=await owner.fetchval("SELECT pg_get_functiondef('public.repository_projection_update_proto()'::regprocedure)")
        await owner.execute('CREATE OR REPLACE FUNCTION repository_projection_update_proto() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END $$')
        assert not await gate.ready(observer,sql)
        try:await gate.install(owner,sql)
        except RuntimeError:pass
        else:raise AssertionError('Changed trigger body silently accepted')
        await owner.execute(definition);assert await gate.ready(observer,sql)
        await owner.execute('ALTER TABLE repository_event_projection_proto DROP CONSTRAINT repository_event_projection_proto_pkey')
        await owner.execute('ALTER TABLE repository_event_projection_proto ADD PRIMARY KEY(event_id) DEFERRABLE INITIALLY IMMEDIATE')
        assert not await gate.ready(observer,sql)
        try:await gate.install(owner,sql)
        except RuntimeError:pass
        else:raise AssertionError('Deferrable conflict key silently accepted')
        await owner.execute('ALTER TABLE repository_event_projection_proto DROP CONSTRAINT repository_event_projection_proto_pkey')
        await owner.execute('ALTER TABLE repository_event_projection_proto ADD PRIMARY KEY(event_id)')
        assert await gate.ready(observer,sql)
        marker=await owner.fetchval('SELECT value FROM settings WHERE key=$1',gate.KEY)
        await owner.execute('DELETE FROM settings WHERE key=$1',gate.KEY)
        assert not await gate.ready(observer,sql)
        try:await gate.install(owner,sql)
        except RuntimeError:pass
        else:raise AssertionError('Unmarked existing table was rebuilt')
        await owner.execute('INSERT INTO settings(key,value) VALUES($1,$2::jsonb)',gate.KEY,marker)
        assert await gate.ready(observer,sql)
        assert await owner.fetchval('SELECT count(*) FROM events')==await owner.fetchval('SELECT count(*) FROM repository_event_projection_proto')==2000
        print(json.dumps({'pass':True,'prototype_only':True,'synthetic_events':2000,'real_downloads':0,'failed_install_rolled_back':True,
            'marker_hidden_until_commit':True,'parallel_installers':[r['changed'] for r in results],
            'idempotent_reinstall_seconds':round(reinstall_seconds,4),'old_reader_not_blocked_or_rebuilt':True,
            'changed_sql_rejected':True,'disabled_trigger_rejected':True,'changed_function_rejected':True,'invalid_conflict_key_rejected':True,'unmarked_existing_table_rejected':True,'restored_ready':True,
            'marker':json.loads(marker)}))
    finally:await observer.close();await other.close();await owner.close()

asyncio.run(main())
