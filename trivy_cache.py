import asyncio
import json
import logging
import os
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from operations import schedule

LOG = logging.getLogger("osa")
ROOT = Path(os.getenv("TRIVY_SHARED_DB", "/trivy-db"))
DATABASES = {"db": ("trivy.db", "--download-db-only"),
             "java-db": ("trivy-java.db", "--download-java-db-only")}


def snapshot(kind):
    current = ROOT / f"current-{kind}"
    return current.resolve() if (current / DATABASES[kind][0]).is_file() else None


def read_metadata(path):
    data = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid Trivy metadata")
    for key in ("UpdatedAt", "NextUpdate"):
        value = data.get(key)
        if not isinstance(value, str) or datetime.fromisoformat(value).tzinfo is None:
            raise ValueError(f"Invalid Trivy metadata field: {key}")
    return data


def metadata(kind):
    path = snapshot(kind)
    if path:
        try:
            return read_metadata(path)
        except (OSError, ValueError):
            LOG.warning("Cannot read metadata for Trivy %s", kind)
    return {}


def fresh(kind):
    try:
        return datetime.fromisoformat(metadata(kind)["NextUpdate"]) > datetime.now(timezone.utc)
    except (OSError, ValueError, KeyError):
        return False


def publish(staging, kind):
    source = staging / kind
    if not (source / DATABASES[kind][0]).is_file():
        raise RuntimeError(f"Missing {kind} in Trivy refresh")
    read_metadata(source)
    destination = ROOT / f"{kind}-{staging.name.removeprefix('.staging-')}"
    source.rename(destination)
    pointer = staging / "link"
    pointer.symlink_to(destination.name, target_is_directory=True)
    previous = snapshot(kind)
    if previous:
        os.utime(previous)
    pointer.replace(ROOT / f"current-{kind}")
    for old in ROOT.glob(f"{kind}-snapshot-*"):
        if old != destination and time.time() - old.stat().st_mtime > 7200:
            shutil.rmtree(old)


def seed(directory, kind="db"):
    ROOT.mkdir(parents=True, exist_ok=True)
    if snapshot(kind):
        return
    with tempfile.TemporaryDirectory(prefix=".staging-snapshot-", dir=ROOT) as tmp:
        staging = Path(tmp)
        shutil.copytree(Path(directory) / kind, staging / kind)
        publish(staging, kind)


async def refresh(kind):
    if fresh(kind):
        current = metadata(kind)
        return False, f"Снимок от {current.get('UpdatedAt', '—')}, актуален до {current['NextUpdate']}"
    with tempfile.TemporaryDirectory(prefix=".staging-snapshot-", dir=ROOT) as tmp:
        process = await asyncio.create_subprocess_exec(
            "trivy", "image", "--quiet", "--cache-dir", tmp, DATABASES[kind][1], "--timeout", "30m",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), 31 * 60)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            if process.returncode is None:
                process.kill()
            await process.wait()
            raise
        if process.returncode:
            raise RuntimeError(stderr.decode(errors="replace")[-1200:])
        publish(Path(tmp), kind)
        LOG.info("Published Trivy %s metadata: %s", kind, metadata(kind))
        return True, f"Опубликован снимок от {metadata(kind)['UpdatedAt']}"


async def updater(db):
    ROOT.mkdir(parents=True, exist_ok=True)
    legacy = os.getenv("TRIVY_LEGACY_DB")
    if legacy and (Path(legacy) / "db" / "trivy.db").is_file():
        try:
            await asyncio.to_thread(seed, legacy)
        except (OSError, ValueError, RuntimeError):
            LOG.warning("Cannot import legacy Trivy cache", exc_info=True)
    await asyncio.gather(*(schedule(db, f"trivy-{kind}", 300, lambda kind=kind: refresh(kind))
                           for kind in DATABASES))
