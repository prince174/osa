import argparse
import asyncio
import hashlib
import io
import json
import math
import os
import sys
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp import web

NEXUS = "http://benchmark-nexus:8081"
REPO = "osa-nexus-million"


def jar():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(zipfile.ZipInfo("META-INF/MANIFEST.MF"), "Manifest-Version: 1.0\n\n")
    return data.getvalue()


PAYLOAD = jar()


def fixture():
    async def serve(request):
        headers = {"Last-Modified": "Mon, 16 Nov 2026 00:00:00 GMT"}
        if request.headers.get("If-Modified-Since"):
            return web.Response(status=304, headers=headers)
        return web.Response(body=PAYLOAD, content_type="application/java-archive", headers=headers)

    app = web.Application()
    app.router.add_get("/maven2/{path:.*}", serve)
    web.run_app(app, host="0.0.0.0", port=8090, access_log=None)


async def configure(auth):
    body = {
        "name": REPO, "online": True,
        "storage": {"blobStoreName": "default", "strictContentTypeValidation": True},
        "proxy": {"remoteUrl": "http://nexus-million-proxy:8080/maven/", "contentMaxAge": 0, "metadataMaxAge": 0},
        "negativeCache": {"enabled": False, "timeToLive": 60},
        "httpClient": {"blocked": False, "autoBlock": False},
        "maven": {"versionPolicy": "MIXED", "layoutPolicy": "STRICT", "contentDisposition": "INLINE"},
    }
    async with aiohttp.ClientSession(auth=auth) as client:
        async with client.post(f"{NEXUS}/service/rest/v1/repositories/maven/proxy", json=body) as response:
            if response.status != 201:
                raise RuntimeError(f"Nexus config {response.status}: {await response.text()}")


def tracer():
    trace = aiohttp.TraceConfig()
    mapping = {
        "on_connection_queued_start": "pool", "on_connection_create_start": "connect",
        "on_connection_reuseconn": "reused_connection",
        "on_request_headers_sent": "response_headers",
    }
    for signal, stage in mapping.items():
        async def mark(session, context, params, stage=stage):
            context.trace_request_ctx["phase"] = stage
            if stage == "reused_connection":
                context.trace_request_ctx["reused"] = True
        getattr(trace, signal).append(mark)
    return trace


async def reconcile(db, run, successes, slots, matched):
    seen = bytearray(len(successes))
    exact = 0
    duplicates = unexpected = audited = missing_stored = 0
    mismatches = {}
    async with db.transaction(readonly=True):
        async for row in db.cursor("""
            SELECT e.reference, EXISTS (
                SELECT 1 FROM states s WHERE s.event_id=e.id AND s.state='stored'
            ) AS stored
            FROM events e WHERE e.reference LIKE $1
        """, f"org/osa/{run}/%", prefetch=5000):
            reference = row["reference"]
            audited += 1
            if not row["stored"]:
                missing_stored += 1
            artifact = int(reference.split("/")[3].removeprefix("pkg-"))
            matched[artifact] += 1
            token = reference.partition(f"?osa_attempt={run}-")[2]
            if not token:
                continue
            exact += 1
            index = int(token)
            if index >= len(successes) or index % slots != artifact:
                unexpected += 1
            elif seen[index]:
                duplicates += 1
            else:
                seen[index] = 1
    for index, count in enumerate(matched):
        client = sum(successes[index::slots])
        if count != client:
            mismatches[index] = {"http_ok": client, "events": count}
    return {
        "audited": audited, "correlated_by_attempt_id": exact, "duplicate_ids": duplicates,
        "unexpected_ids": unexpected, "missing_stored": missing_stored,
        "missing_success_ids": sum(ok and not observed for ok, observed in zip(successes, seen)) if exact else None,
        "surplus_non_success_ids": sum(observed and not ok for ok, observed in zip(successes, seen)) if exact else None,
        "mismatched_paths": len(mismatches), "path_mismatch_examples": dict(list(mismatches.items())[:30]),
    }


async def run(args, auth):
    statuses, latency, errors = Counter(), Counter(), Counter()
    successes = bytearray(args.count)
    slots = min(args.slots, args.count)
    output = Path(args.output)
    started_at = datetime.now(timezone.utc).isoformat()
    origin = time.perf_counter()
    next_id = active = peak = 0
    progress = []
    async with aiohttp.ClientSession(auth=auth, trace_configs=[tracer()],
                                     connector=aiohttp.TCPConnector(limit=args.parallel, keepalive_timeout=10),
                                     timeout=aiohttp.ClientTimeout(total=60, sock_connect=10, sock_read=45)) as client:
        async def lane(error_file):
            nonlocal next_id, active, peak
            while next_id < args.count:
                i = next_id
                next_id += 1
                name = f"pkg-{i % slots:05d}"
                url = f"{NEXUS}/repository/{REPO}/org/osa/{args.run}/{name}/1/{name}-1.jar"
                start = time.perf_counter()
                trace = {"phase": "start", "reused": False}
                active += 1
                peak = max(peak, active)
                try:
                    async with client.get(url, params={"osa_attempt": f"{args.run}-{i}"}, trace_request_ctx=trace,
                                          allow_redirects=False) as response:
                        trace["phase"] = "response_body"
                        body = await response.read()
                        result = str(response.status)
                        if response.status == 200 and body == PAYLOAD:
                            successes[i] = 1
                        elif response.status == 200:
                            result = "body_mismatch"
                        if not successes[i]:
                            raise RuntimeError(f"{result}, bytes={len(body)}")
                except (aiohttp.ClientError, OSError, asyncio.TimeoutError, RuntimeError) as exc:
                    if not isinstance(exc, RuntimeError):
                        result = "client_error"
                    key = f"{type(exc).__name__}@{trace['phase']}"
                    errors[key] += 1
                    error_file.write(json.dumps({"id": i, "artifact": name, "type": type(exc).__name__,
                                                **trace, "detail": str(exc), "result": result,
                                                "at_seconds": round(time.perf_counter()-origin, 3)})+"\n")
                finally:
                    active -= 1
                statuses[result] += 1
                latency[int((time.perf_counter()-start)*1000)] += 1

        with output.with_suffix(".errors.jsonl").open("w", encoding="utf-8") as errors_file:
            tasks = asyncio.gather(*(lane(errors_file) for _ in range(args.parallel)))
            while not tasks.done():
                await asyncio.wait({tasks}, timeout=15)
                point = {"seconds": round(time.perf_counter()-origin, 3), "sent": next_id,
                         "finished": sum(statuses.values()), "ok": statuses["200"]}
                progress.append(point)
                print(json.dumps(point), flush=True)
                output.with_suffix(".progress.json").write_text(json.dumps({
                    **point, "target": args.count, "peak": peak, "statuses": dict(statuses), "errors": dict(errors),
                    "started_at_utc": started_at, "run_id": args.run,
                }), encoding="utf-8")
            await tasks
    duration = time.perf_counter()-origin
    db = await asyncpg.connect(os.environ["DATABASE_URL"], command_timeout=240)
    try:
        last = None
        for _ in range(45):
            count = await db.fetchval("SELECT count(*) FROM events WHERE reference LIKE $1", f"org/osa/{args.run}/%")
            if count >= statuses["200"] or count == last:
                break
            last = count
            await asyncio.sleep(2)
        audit = await reconcile(db, args.run, successes, slots, [0]*slots)
    finally:
        await db.close()
    cumulative = 0
    percentiles = {}
    for ms,count in sorted(latency.items()):
        cumulative += count
        for rank in (50,95,99):
            if cumulative >= math.ceil(args.count*rank/100):
                percentiles.setdefault(f"p{rank}", ms)
    report = {"started_at_utc": started_at, "run_id": args.run, "count": args.count, "http_attempted": next_id,
              "peak_in_flight": peak, "artifact_paths": slots, "seconds": round(duration, 3),
              "attempts_per_second": round(next_id/duration, 1), "payload_bytes": len(PAYLOAD),
              "payload_sha256": hashlib.sha256(PAYLOAD).hexdigest(), "statuses": dict(statuses),
              "errors": dict(errors), "latency_ms": percentiles, "audit": audit, "milestones": progress}
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="milestones"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("fixture", "configure", "run"))
    parser.add_argument("--run", default="mill")
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--parallel", type=int, default=128)
    parser.add_argument("--slots", type=int, default=4096)
    parser.add_argument("--output", default="/tmp/nexus-million.json")
    args = parser.parse_args()
    if args.mode == "fixture":
        fixture()
    else:
        credentials = aiohttp.BasicAuth("admin", sys.stdin.readline().strip())
        asyncio.run(configure(credentials) if args.mode == "configure" else run(args, credentials))
