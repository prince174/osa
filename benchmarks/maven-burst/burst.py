import asyncio
import csv
import hashlib
import io
import json
import math
import os
import random
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp import web


COUNT = 1000
UPSTREAM_DELAY = 0.02
OSV_DELAY = 0.005
OUT = Path(__file__).parent


def jar_fixture():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(zipfile.ZipInfo("META-INF/MANIFEST.MF"), "Manifest-Version: 1.0\n")
        archive.writestr(zipfile.ZipInfo("fixture.bin"), random.Random(17).randbytes(65536))
    return buffer.getvalue()


async def run():
    payload = jar_fixture()
    digest = hashlib.sha256(payload).hexdigest()
    upstream_active = 0
    upstream_peak = 0
    upstream_total = 0
    osv_total = 0

    async def upstream(request):
        nonlocal upstream_active, upstream_peak, upstream_total
        upstream_active += 1
        upstream_total += 1
        upstream_peak = max(upstream_peak, upstream_active)
        try:
            await asyncio.sleep(UPSTREAM_DELAY)
            return web.Response(body=payload, content_type="application/java-archive")
        finally:
            upstream_active -= 1

    async def osv(request):
        nonlocal osv_total
        query = await request.json()
        if query["package"]["ecosystem"] != "Maven":
            raise web.HTTPBadRequest()
        osv_total += 1
        await asyncio.sleep(OSV_DELAY)
        return web.json_response({"vulns": []})

    mock = web.Application()
    mock.router.add_get("/maven2/{path:.*}", upstream)
    mock.router.add_post("/v1/query", osv)
    runner = web.AppRunner(mock)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", 8090).start()
    db = await asyncpg.connect(os.environ["DATABASE_URL"])
    try:
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(limit=0, force_close=True),
            timeout=aiohttp.ClientTimeout(total=45),
        ) as session:
            for _ in range(60):
                try:
                    async with session.get("http://proxy:8080/healthz") as response:
                        if response.status == 200:
                            break
                except aiohttp.ClientError:
                    pass
                await asyncio.sleep(0.5)
            else:
                raise RuntimeError("Proxy is not ready")
            if await db.fetchval("SELECT count(*) FROM events"):
                raise RuntimeError("Benchmark requires an empty test database")

            gate = asyncio.Event()
            active = 0
            active_peak = 0
            start = 0.0

            async def download(index):
                nonlocal active, active_peak
                await gate.wait()
                entered = time.perf_counter()
                name = f"pkg-{index:04d}"
                url = f"http://proxy:8080/maven/org/osa/benchmark/{name}/1.0/{name}-1.0.jar"
                active += 1
                active_peak = max(active_peak, active)
                status, size, correct, error = 0, 0, False, ""
                try:
                    async with session.get(url) as response:
                        status = response.status
                        body = await response.read()
                        size, correct = len(body), hashlib.sha256(body).hexdigest() == digest
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
                    error = f"{type(exc).__name__}: {exc}"
                finally:
                    active -= 1
                end = time.perf_counter()
                return (name, status, size, correct, round((entered-start)*1000, 3),
                        round((end-entered)*1000, 3), round((end-start)*1000, 3), error)

            async def sample():
                row = await db.fetchrow("""
                    SELECT count(*) AS total, count(*) FILTER (WHERE phase='stored') AS stored,
                           count(*) FILTER (WHERE phase='processing') AS processing,
                           count(*) FILTER (WHERE phase='done' AND success) AS success,
                           count(*) FILTER (WHERE phase='done' AND NOT success) AS failed
                    FROM events
                """)
                return {"seconds": round(time.perf_counter()-start, 3), **dict(row)}

            timeline = []

            async def monitor():
                while True:
                    point = await sample()
                    timeline.append(point)
                    if point["success"] + point["failed"] >= COUNT or point["seconds"] >= 90:
                        return
                    await asyncio.sleep(0.1)

            jobs = [asyncio.create_task(download(i)) for i in range(COUNT)]
            await asyncio.sleep(0)
            started_at = datetime.now(timezone.utc)
            start = time.perf_counter()
            gate.set()
            monitor_task = asyncio.create_task(monitor())
            rows = await asyncio.gather(*jobs)
            http_seconds = time.perf_counter() - start
            await monitor_task

        integrity = dict(await db.fetchrow("""
            SELECT count(*) AS event_count, count(DISTINCT scan_id) AS distinct_scans,
                   count(*) FILTER (WHERE history=ARRAY['stored','processing','done']) AS valid_histories,
                   count(*) FILTER (WHERE reused) AS reused
            FROM (
                SELECT e.scan_id,e.reused,array_agg(s.state ORDER BY s.id) AS history
                FROM events e JOIN states s ON s.event_id=e.id GROUP BY e.id
            ) history
        """))
        points = sorted(row[5] for row in rows)
        counts = Counter(row[1] for row in rows)
        result = {
            "started_at_utc": started_at.isoformat(),
            "requests": COUNT, "client_peak_in_flight": active_peak, "upstream_peak_in_flight": upstream_peak,
            "upstream_requests": upstream_total, "osv_requests": osv_total,
            "status_counts": dict(counts), "payload_bytes": len(payload), "payload_sha256": digest,
            "matching_payloads": sum(row[3] for row in rows), "bytes_received": sum(row[2] for row in rows),
            "http_seconds": round(http_seconds, 3), "http_requests_per_second": round(COUNT/http_seconds, 1),
            "launch_spread_ms": max(row[4] for row in rows),
            "latency_ms": {"min": points[0], "p50": points[math.ceil(COUNT*0.50)-1],
                           "p95": points[math.ceil(COUNT*0.95)-1], "p99": points[math.ceil(COUNT*0.99)-1],
                           "max": points[-1]},
            "test_delays_ms": {"maven": UPSTREAM_DELAY*1000, "osv": OSV_DELAY*1000},
            "max_stored_observed": max(point["stored"] for point in timeline),
            "first_sample_all_persisted_seconds": next((p["seconds"] for p in timeline if p["total"] == COUNT), None),
            "final_sample": timeline[-1],
            "postgres_integrity": integrity,
            "pass": counts == {200: COUNT} and all(row[3] for row in rows)
                    and timeline[-1]["success"] == COUNT and integrity["valid_histories"] == COUNT
                    and integrity["distinct_scans"] == COUNT and active_peak == COUNT,
        }
        with (OUT / "requests.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(("package", "status", "bytes", "sha256_matches", "start_ms", "latency_ms", "end_ms", "error"))
            writer.writerows(rows)
        with (OUT / "queue.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(timeline[0]))
            writer.writeheader()
            writer.writerows(timeline)
        (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2), flush=True)
        if not result["pass"]:
            raise SystemExit(1)
    finally:
        await db.close()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run())
