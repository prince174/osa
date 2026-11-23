"""Disposable PostgreSQL outage/crash/replay acceptance test; see run commands in report."""
import asyncio
import json
import logging
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

import asyncpg
import durable_spool as spool
import operations as ops
from db_logging import DatabaseHandler, persist
from osa import ObservationSpool, record_observations

DSN = 'postgresql://postgres@127.0.0.1/postgres'


async def main(mode):
    if mode == 'init':
        db = await asyncpg.connect(DSN)
        await db.execute(Path('/app/schema.sql').read_text())
        await db.close()
        return
    db = await asyncpg.create_pool(DSN, min_size=0, max_size=4, timeout=1, command_timeout=3)
    queue = ObservationSpool()
    logs = DatabaseHandler('failure-test')
    if mode == 'outage':
        events = [('maven', 'fixture', 'durable:component', str(i), 'failure-test', str(i))
                  for i in range(1000)]
        ids = queue.journal.put_many(events)
        for i in range(1000):
            logs.emit(logging.LogRecord('osa', logging.WARNING, __file__, 1, f'durable-log-{i}', (), None))
        log_ids = [row[0] for row in logs.journal.peek(2000)]
        Path('/evidence/expected.json').write_text(json.dumps({'events': ids, 'logs': log_ids}))
        asyncio.create_task(record_observations(queue, db))
        asyncio.create_task(persist(db, logs))
        await asyncio.sleep(4)
        assert queue.qsize() == 1000 and logs.journal.count() == 1000
        print('OUTAGE_READY: 1000 events + 1000 logs retained; kill this process', flush=True)
        await asyncio.Event().wait()
    expected = json.loads(Path('/evidence/expected.json').read_text())
    # Simulate ambiguous acknowledgement: PostgreSQL commits, process never deletes local IDs.
    _, batch = spool.pending('events', queue.journal.root, 100)
    await ops.store_events(db, [r[2] for r in batch], [uuid.UUID(r[0]) for r in batch],
                           [datetime.fromisoformat(r[1]) for r in batch])
    tasks = [asyncio.create_task(record_observations(queue, db)) for _ in range(2)]
    tasks += [asyncio.create_task(persist(db, logs)) for _ in range(2)]
    assert await spool.flush(queue.journal, 60)
    assert await spool.flush(logs.journal, 60)
    actual = await db.fetch('SELECT observation_id FROM events')
    assert {str(r[0]) for r in actual} == set(expected['events']) and len(actual) == 1000
    actual_logs = await db.fetch('SELECT id FROM service_logs')
    assert {str(r[0]) for r in actual_logs} == set(expected['logs']) and len(actual_logs) == 1000
    assert await db.fetchval("SELECT count(*) FROM states WHERE state='stored'") == 1000
    os.environ['OSA_SCAN_EVERY_EVENT'] = '1'
    event = ('npm', 'fixture', 'repeat-component', '1', 'failure-test', 'repeat')
    await ops.store_events(db, [event] * 3)
    for _ in range(3):
        row = await ops.claim(db, 'npm', 'test')
        assert row is not None
        await ops.complete_event(db, row, [], [], None)
    assert await db.fetchval("SELECT count(*) FROM events WHERE phase='done' AND NOT reused") == 3
    os.environ['OSA_SPOOL_RESERVE_BYTES'] = str(10**30)
    try:
        queue.journal.put_many([event])
        raise AssertionError('Disk reserve must reject admission')
    except spool.SpoolUnavailable:
        pass
    result = {'outage_events': 1000, 'outage_logs': 1000, 'missing': 0, 'duplicates': 0,
              'ambiguous_commit_replayed': 100, 'concurrent_drainers': 2,
              'independent_scan_claims': 3, 'disk_reserve_rejects': True}
    Path('/evidence/result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await db.close()


asyncio.run(main(sys.argv[1]))
