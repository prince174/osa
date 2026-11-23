import argparse
import asyncio
import hashlib
import io
import json
import math
import os
import random
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp import web


NEXUS = "http://benchmark-nexus:8081"
DOCKER = "http://benchmark-nexus:5000"
ACCEPT = ", ".join(f"application/vnd.{kind}+json" for kind in (
    "oci.image.index.v1", "oci.image.manifest.v1", "docker.distribution.manifest.list.v2",
    "docker.distribution.manifest.v2",
))
IMAGES = (
    ("library/alpine", "3.20.3"), ("library/alpine", "3.21.3"),
    ("library/alpine", "3.22.0"), ("library/busybox", "1.36.1"),
    ("library/busybox", "1.37.0"), ("library/hello-world", "linux"),
)


def fixture_payload():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(zipfile.ZipInfo("META-INF/MANIFEST.MF"), "Manifest-Version: 1.0\n")
        archive.writestr(zipfile.ZipInfo("fixture.bin"), random.Random(17).randbytes(65536))
    return buffer.getvalue()


def serve_fixture():
    payload = fixture_payload()

    async def upstream(request):
        await asyncio.sleep(0.020)
        return web.Response(body=payload, content_type="application/java-archive")

    async def osv(request):
        await request.json()
        await asyncio.sleep(0.005)
        return web.json_response({"vulns": []})

    app = web.Application()
    app.router.add_get("/maven2/{path:.*}", upstream)
    app.router.add_post("/v1/query", osv)
    app.router.add_post("/v1/querybatch", osv_batch)
    web.run_app(app, host="0.0.0.0", port=8090, access_log=None)


async def osv_batch(request):
    data = await request.json()
    return web.json_response({"results": [{} for _ in data["queries"]]})


async def configure(session, auth, kinds=("maven", "docker")):
    for kind in kinds:
        data = {
            "name": f"osa-{kind}", "online": True,
            "storage": {"blobStoreName": "default", "strictContentTypeValidation": True},
            "proxy": {
                "remoteUrl": "http://osa-proxy:8080/" + ("maven/" if kind == "maven" else ""),
                "contentMaxAge": 1440, "metadataMaxAge": 60,
            },
            "negativeCache": {"enabled": False, "timeToLive": 60},
            "httpClient": {"blocked": False, "autoBlock": False},
        }
        if kind == "maven":
            data["maven"] = {"versionPolicy": "MIXED", "layoutPolicy": "STRICT", "contentDisposition": "INLINE"}
        else:
            data["docker"] = {"v1Enabled": False, "forceBasicAuth": True, "httpPort": 5000}
            data["dockerProxy"] = {"indexType": "REGISTRY", "cacheForeignLayers": False}
        async with session.post(f"{NEXUS}/service/rest/v1/repositories/{kind}/proxy", auth=auth, json=data) as response:
            if response.status != 201:
                raise RuntimeError(f"{kind} configuration: HTTP {response.status}, {await response.text()}")
    print(f"Nexus proxy repositories created: {', '.join(kinds)}", flush=True)


async def reset_docker(session, auth):
    async with session.delete(f"{NEXUS}/service/rest/v1/repositories/osa-docker", auth=auth) as response:
        if response.status not in (204, 404):
            raise RuntimeError(f"Docker repository reset: HTTP {response.status}")
    await configure(session, auth, ("docker",))


async def resolve_images(session):
    resolved = []
    for name, tag in IMAGES:
        async with session.get("https://auth.docker.io/token", params={
            "service": "registry.docker.io", "scope": f"repository:{name}:pull",
        }) as response:
            response.raise_for_status()
            token = (await response.json())["token"]
        async with session.get(f"https://registry-1.docker.io/v2/{name}/manifests/{tag}",
                               headers={"Authorization": f"Bearer {token}", "Accept": ACCEPT}) as response:
            response.raise_for_status()
            blob = await response.read()
            index = json.loads(blob)
        manifest = next((entry["digest"] for entry in index.get("manifests", [])
                         if entry.get("platform", {}).get("os") == "linux"
                         and entry.get("platform", {}).get("architecture") == "amd64"), None)
        if not manifest and "layers" in index:
            manifest = "sha256:" + hashlib.sha256(blob).hexdigest()
        if not manifest:
            raise RuntimeError(f"No linux/amd64 manifest for {name}:{tag}")
        resolved.append((name, tag, manifest))
    if len({(name, digest) for name, _, digest in resolved}) != len(resolved):
        raise RuntimeError("Image references resolve to duplicate scan inputs")
    return resolved


async def get_bytes(session, url, auth, headers=None):
    async with session.get(url, auth=auth, headers=headers) as response:
        body = await response.read()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} at {url}: {body[:160]!r}")
        return body


async def fetch_maven(session, auth, name, fixture_hash):
    body = await get_bytes(
        session, f"{NEXUS}/repository/osa-maven/org/osa/e2e/{name}/1.0/{name}-1.0.jar", auth,
    )
    if hashlib.sha256(body).hexdigest() != fixture_hash:
        raise RuntimeError("Maven SHA-256 mismatch")
    return len(body), 1


async def fetch_image(session, auth, name, digest):
    base = f"{DOCKER}/v2/{name}"
    manifest = await get_bytes(session, f"{base}/manifests/{digest}", auth, {"Accept": ACCEPT})
    if "sha256:" + hashlib.sha256(manifest).hexdigest() != digest:
        raise RuntimeError("OCI manifest SHA-256 mismatch")
    parsed = json.loads(manifest)
    descriptors = [parsed["config"], *parsed["layers"]]
    total = len(manifest)
    for descriptor in descriptors:
        blob_digest = descriptor["digest"]
        body = await get_bytes(session, f"{base}/blobs/{blob_digest}", auth)
        if len(body) != descriptor["size"] or "sha256:" + hashlib.sha256(body).hexdigest() != blob_digest:
            raise RuntimeError(f"OCI blob SHA-256 or size mismatch for {blob_digest}")
        total += len(body)
    return total, len(descriptors) + 1


class Resources:
    def __init__(self, pods):
        root = Path("/host-cgroup")
        self.paths = defaultdict(list)
        for component, uid in pods:
            suffix = uid.replace("-", "_")
            paths = list(root.glob(f"**/*pod{suffix}.slice")) or list(root.glob(f"**/pod{uid}"))
            if len(paths) != 1 or not (paths[0] / "cpu.stat").is_file():
                raise RuntimeError(f"No unique cgroup v2 directory for {component} {uid}")
            self.paths[component].append(paths[0])
        self.previous = None

    def measure(self, now):
        current = {}
        for component, paths in self.paths.items():
            cpu, ram = 0, 0
            for path in paths:
                stat = dict(line.split() for line in (path / "cpu.stat").read_text().splitlines())
                cpu += int(stat["usage_usec"])
                ram += int((path / "memory.current").read_text())
            current[component] = (cpu, ram)
        rows = []
        if self.previous:
            before, start = self.previous
            rows = [{"component": name, "cpu_mcores": round((cpu - before[name][0])/(now-start)/1000, 2),
                     "ram_mib": round(ram/1048576, 2)} for name, (cpu, ram) in current.items()]
        self.previous = current, now
        return rows


def percentile(values, fraction):
    return round(values[math.ceil(len(values)*fraction) - 1], 3)


async def run(session, auth, mode, resources):
    db = await asyncpg.connect(os.environ["DATABASE_URL"])
    try:
        await db.execute("SELECT 1 FROM events LIMIT 1")
        kind = "maven" if mode == "maven" else "image"
        if await db.fetchval("SELECT count(*) FROM events e JOIN scans s ON s.id=e.scan_id WHERE s.kind=$1", kind):
            raise RuntimeError(f"The {mode} run requires a clean queue for {kind}")
        names = [f"pkg-{i:04d}" for i in range(1000)] if mode == "maven" else await resolve_images(session)
        fixture_hash = hashlib.sha256(fixture_payload()).hexdigest()
        gate = asyncio.Event()
        start = 0.0
        active = peak = 0

        async def request(case):
            nonlocal active, peak
            await gate.wait()
            entered = time.perf_counter()
            active += 1
            peak = max(peak, active)
            result = {"name": case if mode == "maven" else f"{case[0]}:{case[1]}",
                      "digest": None if mode == "maven" else case[2], "ok": False}
            try:
                byte_count, http_count = (
                    await fetch_maven(session, auth, case, fixture_hash) if mode == "maven"
                    else await fetch_image(session, auth, case[0], case[2])
                )
                result.update(ok=True, bytes=byte_count, http_requests=http_count)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as exc:
                result["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                active -= 1
            result["start_ms"] = round((entered-start)*1000, 3)
            result["latency_ms"] = round((time.perf_counter()-entered)*1000, 3)
            return result

        points = []
        async def sample():
            now = time.perf_counter()
            counts = await db.fetchrow("""
                SELECT count(*) AS total,count(*) FILTER (WHERE phase='stored') AS stored,
                    count(*) FILTER (WHERE phase='processing') AS processing,
                    count(*) FILTER (WHERE phase='done' AND success) AS success,
                    count(*) FILTER (WHERE phase='done' AND NOT success) AS failed
                FROM events e JOIN scans s ON s.id=e.scan_id WHERE s.kind=$1
            """, kind)
            return {"seconds": round(now-start, 3), **dict(counts), "resources": resources.measure(now)}

        jobs = [asyncio.create_task(request(case)) for case in names]
        await asyncio.sleep(0)
        started = datetime.now(timezone.utc)
        start = time.perf_counter()
        points.append(await sample())
        gate.set()
        batch = asyncio.gather(*jobs)
        batch.add_done_callback(lambda _: http_finish.append(time.perf_counter() - start))
        http_finish = []
        deadline = 240 if mode == "docker" else 180
        while True:
            await asyncio.sleep(0.25)
            point = await sample()
            points.append(point)
            if (batch.done() and point["success"] + point["failed"] >= len(names)) or point["seconds"] >= deadline:
                break
        rows = await batch
        histories = await db.fetch("""
            SELECT array_agg(st.state ORDER BY st.id) AS history
            FROM events e JOIN states st ON st.event_id=e.id JOIN scans s ON s.id=e.scan_id
            WHERE s.kind=$1 GROUP BY e.id
        """, kind)
        scans = await db.fetch("""
            SELECT subject,version,state,attempts,error,
                   jsonb_array_length(inventory) AS packages,jsonb_array_length(findings) AS findings
            FROM scans WHERE kind=$1 ORDER BY subject,version
        """, kind)
        clean = sum(row["history"] == ["stored", "processing", "done"] for row in histories)
        successful = [row for row in rows if row["ok"]]
        times = sorted(row["latency_ms"] for row in successful)
        resource_peaks = {}
        for sample_at in points:
            for values in sample_at["resources"]:
                name = values["component"]
                maxima = resource_peaks.setdefault(name, {"cpu_mcores": 0, "ram_mib": 0})
                for metric in maxima:
                    maxima[metric] = max(maxima[metric], values[metric])
        summary = {
            "started_at_utc": started.isoformat(), "mode": mode, "items": len(names),
            "client_peak_in_flight": peak, "ok": len(successful),
            "bytes_verified": sum(r["bytes"] for r in successful),
            "http_200_verified": sum(r["http_requests"] for r in successful),
            "http_seconds": round(http_finish[0], 3), "queue_peak": max(p["stored"] for p in points),
            "launch_spread_ms": max(r["start_ms"] for r in rows),
            "latency_ms": {name: percentile(times, value) for name, value in
                           (("p50", .5), ("p95", .95), ("p99", .99), ("max", 1.0))} if times else {},
            "all_persisted_seconds": next((p["seconds"] for p in points if p["total"] >= len(names)), None),
            "scan_seconds": points[-1]["seconds"], "queue_final": {k: v for k, v in points[-1].items() if k != "resources"},
            "state_histories_exact": clean, "scans": len(scans),
            "findings": sum(r["findings"] for r in scans), "packages": sum(r["packages"] for r in scans),
            "resource_peaks": resource_peaks,
            "pass": len(successful) == peak == len(names) == points[-1]["success"] == clean == len(scans),
        }
        return {"summary": summary, "requests": rows, "timeline": points, "scans": [dict(row) for row in scans]}
    finally:
        await db.close()


async def main(args):
    auth = aiohttp.BasicAuth("admin", sys.stdin.readline().strip())
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=0 if args.mode == "maven" else 30),
        timeout=aiohttp.ClientTimeout(total=105),
    ) as session:
        if args.mode == "configure":
            await configure(session, auth)
        elif args.mode == "reset-docker":
            await reset_docker(session, auth)
        else:
            result = await run(session, auth, args.mode, Resources(json.loads(Path(args.pods).read_text())))
            Path(args.output).write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
            print(json.dumps(result["summary"], indent=2), flush=True)
            if not result["summary"]["pass"]:
                raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["fixture", "configure", "reset-docker", "maven", "docker"])
    parser.add_argument("--pods", default="/tmp/pods.json")
    parser.add_argument("--output", default="/tmp/result.json")
    args = parser.parse_args()
    if args.mode == "fixture":
        serve_fixture()
    else:
        asyncio.run(main(args))
