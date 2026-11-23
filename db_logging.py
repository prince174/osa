"""Asynchronous PostgreSQL logging for OSA processes."""

import asyncio
import logging
import os
import re
import socket
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import asyncpg
import durable_spool


class DatabaseHandler(logging.Handler):
    def __init__(self, role):
        super().__init__()
        self.role = role
        self.journal = durable_spool.Journal("logs", role)
        self.dropped = 0
        self.secrets = [value for key, value in os.environ.items()
                        if any(part in key.upper() for part in ("TOKEN", "PASSWORD", "DATABASE_URL"))
                        and len(value) >= 8]

    def emit(self, record):
        if not (record.name.startswith("osa") or record.name == "aiohttp.server"):
            return
        message = self.format(record)
        for secret in self.secrets:
            message = message.replace(secret, "[redacted]")
        message = re.sub(r"(https?://)[^/\s@]+@", r"\1[redacted]@", message, flags=re.IGNORECASE)
        message = re.sub(r"(https?://[^\s?]+)\?[^\s]+", r"\1?[redacted]", message, flags=re.IGNORECASE)
        self.journal.put_many([{
            "date": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "instance": socket.gethostname(), "role": self.role,
            "level": record.levelname, "logger": record.name, "message": message[:16000],
        }])


async def persist(db, handler):
    async def deliver(rows):
        batch = [(uuid.UUID(key), datetime.fromisoformat(p["date"]), p["instance"],
                  p["role"], p["level"], p["logger"], p["message"]) for key, _, p in rows]
        await db.executemany("""
            INSERT INTO service_logs(id,date,instance,role,level,logger,message)
            VALUES ($1,$2,$3,$4,$5,$6,$7) ON CONFLICT(id) DO NOTHING
        """, batch)
    await durable_spool.drain("logs", handler.journal.root, deliver)


@asynccontextmanager
async def database_logs(db, role, handler=None):
    owned = handler is None
    handler = handler or DatabaseHandler(role)
    root = logging.getLogger()
    if owned:
        root.addHandler(handler)
    task = asyncio.create_task(persist(db, handler))
    try:
        logging.getLogger("osa").info("Process %s started", role)
        yield
    finally:
        if owned:
            root.removeHandler(handler)
        try:
            if not await durable_spool.flush(handler.journal, 5):
                print("Unconfirmed PostgreSQL log records retained on disk at shutdown",
                      file=sys.stderr, flush=True)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if owned:
                handler.journal.close()
