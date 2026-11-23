import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp import web


TOTAL = 1_000_000
CONNECTIONS = 512


async def main():
    fixture = web.Application()
    fixture.router.add_get("/maven2/{path:.*}", lambda _: web.Response(body=b"osa-load-fixture"))
    server = web.AppRunner(fixture, access_log=None)
    await server.setup()
    await web.TCPSite(server, "0.0.0.0", 8090).start()
    db = await asyncpg.connect(os.environ["DATABASE_URL"], command_timeout=90)
    try:
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(limit=CONNECTIONS),
            timeout=aiohttp.ClientTimeout(total=30),
        ) as session:
            for _ in range(60):
                try:
                    async with session.get("http://proxy:8080/healthz") as response:
                        if response.status == 200:
                            break
                except aiohttp.ClientError:
                    pass
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Proxy not ready")
            existing = await db.fetchval("SELECT count(*) FROM events")
            if sys.argv[1:] == ["--fill"]:
                missing = TOTAL - existing
                if not 0 < missing <= 1000:
                    raise RuntimeError("The isolated database must be just below the target")
                statuses = Counter()
                for i in range(missing):
                    name = f"sample-{i % 128}"
                    url = f"http://proxy:8080/maven/org/osa/load/{name}/1/{name}-1.jar"
                    async with session.get(url) as response:
                        statuses[str(response.status)] += 1
                        if await response.read() != b"osa-load-fixture":
                            raise RuntimeError("Incorrect response during follow-up")
                final = existing
                for _ in range(50):
                    final = await db.fetchval("SELECT count(*) FROM events")
                    if final >= TOTAL:
                        break
                    await asyncio.sleep(0.1)
                stored = await db.fetchval("SELECT count(*) FROM states WHERE state='stored'")
                result = {"initial": existing, "additional_attempts": missing, "statuses": dict(statuses),
                          "events": final, "stored": stored}
                (Path(__file__).parent / "million-fill.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
                print(json.dumps(result), flush=True)
                if final != TOTAL or stored != TOTAL:
                    raise RuntimeError("Failed to reach the exact event target")
                return
            if existing:
                raise RuntimeError("An empty test database is required")
            cursor = active = peak = 0
            statuses = Counter()
            latency = Counter()
            origin = time.perf_counter()

            async def requests():
                nonlocal cursor, active, peak
                while cursor < TOTAL:
                    position = cursor
                    cursor += 1
                    artifact = f"sample-{position % 128}"
                    url = f"http://proxy:8080/maven/org/osa/load/{artifact}/1/{artifact}-1.jar"
                    started = time.perf_counter()
                    active += 1
                    peak = max(peak, active)
                    try:
                        async with session.get(url) as response:
                            body = await response.read()
                            code = str(response.status) if body == b"osa-load-fixture" or response.status != 200 else "invalid_body"
                    except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
                        code = "client_error"
                    finally:
                        active -= 1
                    statuses[code] += 1
                    latency[int((time.perf_counter()-started)*1000)] += 1

            tasks = asyncio.gather(*(requests() for _ in range(CONNECTIONS)))
            checkpoints = []
            while not tasks.done():
                await asyncio.wait({tasks}, timeout=15)
                point = {"seconds": round(time.perf_counter()-origin, 3), "started": cursor,
                         "responses": sum(statuses.values())}
                checkpoints.append(point)
                print(json.dumps(point), flush=True)
            await tasks
            end_http = time.perf_counter()
            await asyncio.sleep(3)
            states = dict(await db.fetchrow("""
                SELECT (SELECT count(*) FROM events) AS events,
                       (SELECT count(*) FROM states WHERE state='stored') AS stored,
                       (SELECT count(*) FROM scans) AS artifacts
            """))
            thresholds = iter([500_000, 950_000, 990_000])
            boundary = next(thresholds, None)
            percentiles = []
            seen = 0
            for duration, count in sorted(latency.items()):
                seen += count
                while boundary is not None and seen >= boundary:
                    percentiles.append(duration)
                    boundary = next(thresholds, None)
            result = {"logical_attempts": TOTAL, "peak_http_in_flight": peak, "http_attempted": cursor,
                      "statuses": dict(statuses), "http_seconds": round(end_http-origin, 3),
                      "http_requests_per_second": round(TOTAL/(end_http-origin), 1),
                      "latency_ms_integer": dict(zip(("p50", "p95", "p99"), percentiles)),
                      "postgres": states, "milestones": checkpoints,
                      "all_preserved": statuses["200"] == states["events"] == states["stored"] == TOTAL}
            (Path(__file__).parent / "million.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            print(json.dumps(result), flush=True)
    finally:
        await db.close()
        await server.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
