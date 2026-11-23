"""Check bounded logger shutdown, durable retention and replay without PostgreSQL."""
import asyncio
import contextlib
import io
import logging
import os
import tempfile
from pathlib import Path

import db_logging
import durable_spool


class Unavailable:
    async def executemany(self, *args):
        raise OSError('test PostgreSQL outage')


class Recovered:
    def __init__(self):
        self.rows = {}

    async def executemany(self, query, rows):
        for row in rows:
            self.rows[row[0]] = row


async def main():
    original_flush = durable_spool.flush
    original_level = logging.getLogger().level
    original_directory = os.environ.get('OSA_SPOOL_DIR')
    logging.getLogger().setLevel(logging.INFO)

    async def short_flush(journal, timeout):
        return await original_flush(journal, .15)

    try:
        with tempfile.TemporaryDirectory() as directory:
            os.environ['OSA_SPOOL_DIR'] = directory
            durable_spool.flush = short_flush
            stderr = io.StringIO()
            before = list(logging.getLogger().handlers)
            with contextlib.redirect_stderr(stderr):
                async with db_logging.database_logs(Unavailable(), 'shutdown-test'):
                    logging.getLogger('osa').warning('must survive bounded shutdown')
            assert logging.getLogger().handlers == before
            assert 'retained on disk at shutdown' in stderr.getvalue()
            path, rows = durable_spool.pending('logs', Path(directory))
            assert len(rows) == 2
            original_ids = {row[0] for row in rows}
            recovered = Recovered()
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                async with db_logging.database_logs(recovered, 'replacement-process'):
                    pass
            assert not stderr.getvalue()
            assert durable_spool.pending('logs', Path(directory)) == (None, [])
            assert original_ids <= {str(key) for key in recovered.rows}
            assert len(recovered.rows) == 3
            assert logging.getLogger().handlers == before
    finally:
        durable_spool.flush = original_flush
        logging.getLogger().setLevel(original_level)
        if original_directory is None:
            os.environ.pop('OSA_SPOOL_DIR', None)
        else:
            os.environ['OSA_SPOOL_DIR'] = original_directory
    print('PASS logger shutdown warns, retains records, removes handler and replays after recovery')


asyncio.run(main())
