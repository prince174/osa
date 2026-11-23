"""Disk-backed outbox for POSIX block volumes; PostgreSQL acknowledges each UUID."""

import asyncio
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


class SpoolUnavailable(RuntimeError):
    pass


class BatchWriter:
    """Await one FULL-sync group commit before acknowledging any request in it."""
    def __init__(self, journal):
        self.journal = journal
        self.queue = asyncio.Queue(maxsize=4096)

    async def append(self, payload):
        future = asyncio.get_running_loop().create_future()
        await self.queue.put((payload,future))
        await future

    async def run(self):
        batch = []
        try:
            while True:
                batch = [await self.queue.get()]
                await asyncio.sleep(.002)
                while len(batch)<512:
                    try:
                        batch.append(self.queue.get_nowait())
                    except asyncio.QueueEmpty:
                        break
                try:
                    await asyncio.to_thread(self.journal.put_many,[p for p,_ in batch])
                except Exception as exc:
                    error = exc if isinstance(exc,SpoolUnavailable) else SpoolUnavailable('Cannot commit ingress batch')
                    for _,future in batch:
                        if not future.done():
                            future.set_exception(error)
                else:
                    for _,future in batch:
                        if not future.done():
                            future.set_result(None)
                finally:
                    for _ in batch:
                        self.queue.task_done()
                batch = []
        finally:
            while not self.queue.empty():
                batch.append(self.queue.get_nowait())
            for _,future in batch:
                if not future.done():
                    future.set_exception(SpoolUnavailable('Ingress writer stopped before acknowledgement'))


def spool_directory():
    root = Path(os.getenv('OSA_SPOOL_DIR', '/var/lib/osa-spool'))
    root.mkdir(parents=True, exist_ok=True)
    return root


class Journal:
    def __init__(self, category, role, path=None):
        self.category = category
        self.root = spool_directory() if path is None else Path(path).parent
        self.root.mkdir(parents=True, exist_ok=True)
        identity = hashlib.sha256(f'{socket.gethostname()}:{role}'.encode()).hexdigest()[:24]
        self.path = Path(path) if path is not None else self.root / f'{category}-{identity}.sqlite3'
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA synchronous=FULL')
        self.conn.execute('CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY, created TEXT NOT NULL, payload TEXT NOT NULL)')
        self.conn.commit()
        if os.name != 'nt':
            descriptor = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def put_many(self, payloads):
        rows = [(str(uuid.uuid4()), datetime.now(timezone.utc).isoformat(), json.dumps(payload))
                for payload in payloads]
        reserve = int(os.getenv('OSA_SPOOL_RESERVE_BYTES', str(64 * 1024 * 1024)))
        if shutil.disk_usage(self.root).free < reserve:
            raise SpoolUnavailable('Spool disk reserve reached')
        try:
            with self.lock, self.conn:
                self.conn.executemany('INSERT INTO outbox VALUES (?,?,?)', rows)
        except sqlite3.Error as exc:
            raise SpoolUnavailable('Cannot durably store outbox records') from exc
        return [row[0] for row in rows]

    def peek(self, limit):
        with self.lock:
            rows = self.conn.execute('SELECT id,created,payload FROM outbox ORDER BY rowid LIMIT ?', (limit,)).fetchall()
        return [(key, created, json.loads(payload)) for key, created, payload in rows]

    def ack(self, identifiers):
        with self.lock, self.conn:
            self.conn.executemany('DELETE FROM outbox WHERE id=?', [(key,) for key in identifiers])

    def count(self):
        with self.lock:
            return self.conn.execute('SELECT count(*) FROM outbox').fetchone()[0]

    def close(self):
        with self.lock:
            self.conn.close()


def pending(category, root, limit=100):
    # Old pod files stay on the PVC and are replayed by replacement processes.
    for path in sorted(Path(root).glob(f'{category}-*.sqlite3')):
        journal = Journal(category, 'reader', path)
        try:
            rows = journal.peek(limit)
        finally:
            journal.close()
        if rows:
            return path, rows
    return None, []


def acknowledge(category, path, rows):
    journal = Journal(category, 'reader', path)
    try:
        journal.ack([row[0] for row in rows])
    finally:
        journal.close()


async def drain(category, root, deliver, on_error=None):
    while True:
        try:
            path, rows = await asyncio.to_thread(pending, category, root, 2048 if category == "ingress" else 100)
            if not rows:
                await asyncio.sleep(0.1)
                continue
            await deliver(rows)
            await asyncio.to_thread(acknowledge, category, path, rows)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if on_error is not None:
                on_error(exc)
            await asyncio.sleep(1)
            continue


async def flush(journal, timeout=5):
    async def wait_empty():
        while await asyncio.to_thread(pending, journal.category, journal.root, 1) != (None, []):
            await asyncio.sleep(0.1)
    try:
        await asyncio.wait_for(wait_empty(), timeout)
        return True
    except asyncio.TimeoutError:
        return False
