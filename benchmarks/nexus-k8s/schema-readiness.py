"""Use only a disposable PostgreSQL; all DDL is confined to a new test database."""
import asyncio
import uuid
from pathlib import Path

import asyncpg
import osa
import operations as ops


async def still_waiting(task):
    try:
        await asyncio.wait_for(asyncio.shield(task), 1.1)
    except asyncio.TimeoutError:
        return
    raise AssertionError('Worker became ready before observation UUID migration completed')


async def main():
    admin = await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
    name = 'osa_schema_gate_' + uuid.uuid4().hex
    await admin.execute(f'CREATE DATABASE "{name}"')
    db = None
    waiter = None
    try:
        db = await asyncpg.create_pool(f'postgresql://postgres@127.0.0.1/{name}', min_size=1)
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('DROP INDEX events_observation_id; ALTER TABLE events DROP COLUMN observation_id')
        waiter = asyncio.create_task(osa.wait_for_schema(db))
        await still_waiting(waiter)
        await db.execute('ALTER TABLE events ADD COLUMN observation_id uuid')
        await still_waiting(waiter)
        await db.execute('CREATE INDEX events_observation_id ON events(observation_id)')
        await still_waiting(waiter)
        await db.execute('DROP INDEX events_observation_id; CREATE UNIQUE INDEX events_observation_id ON events(observation_id)')
        await asyncio.wait_for(waiter, 3)
        event = ('maven', 'fixture', 'schema:check', '1', 'test', 'check-1.jar')
        key = uuid.uuid4()
        await ops.store_events(db, [event], [key])
        await ops.store_events(db, [event], [key])
        assert await db.fetchval('SELECT count(*) FROM events') == 1
        assert await db.fetchval("SELECT count(*) FROM states WHERE state='stored'") == 1
        print('PASS schema readiness waits for UUID column and valid unique index; delivery remains idempotent')
    finally:
        if waiter is not None:
            waiter.cancel()
            await asyncio.gather(waiter, return_exceptions=True)
        if db is not None:
            await db.close()
        await admin.execute(f'DROP DATABASE "{name}"')
        await admin.close()


asyncio.run(main())
