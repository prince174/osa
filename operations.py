import asyncio
import json
import logging
import os
import socket
import ssl
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import asyncpg
import image_store

LOG = logging.getLogger("osa")
INSTANCE = socket.gethostname()
FEEDS = {
    "osv_vuln": "OSV · уязвимости Maven",
    "osv_npm": "OSV · уязвимости npm",
    "osv_pypi": "OSV · уязвимости PyPI",
    "osv_go": "OSV · уязвимости Go modules",
    "osv_gem": "OSV · уязвимости RubyGems",
    "osv_nuget": "OSV · уязвимости NuGet",
    "osv_cargo": "OSV · уязвимости Cargo",
    "osv_composer": "OSV · уязвимости Composer",
    "trivy_vuln": "Trivy DB · уязвимости образов",
    "openssf": "OpenSSF Malicious Packages · через OSV",
}
PACKAGE_FEEDS = {
    'maven':'osv_vuln','npm':'osv_npm','pypi':'osv_pypi','go':'osv_go',
    'gem':'osv_gem','nuget':'osv_nuget','cargo':'osv_cargo','composer':'osv_composer',
}
KUBE = Path("/var/run/secrets/kubernetes.io/serviceaccount")
IN_CLUSTER = bool(os.getenv("OSA_KUBERNETES"))

async def setting(db, key):
    return json.loads(await db.fetchval("SELECT value FROM settings WHERE key=$1", key))


async def save_setting(db, key, value):
    await db.execute("UPDATE settings SET value=$2::jsonb WHERE key=$1", key, json.dumps(value))


async def schedule(db, name, interval, action):
    while True:
        delay = min(interval, 5)
        try:
            async with db.acquire() as conn:
                lock = await conn.fetchval("SELECT pg_try_advisory_lock(hashtextextended($1,0))", f"osa:{name}")
                if lock:
                    try:
                        remaining = await conn.fetchval("""
                            SELECT extract(epoch FROM next_at-now())::double precision
                            FROM scheduler_status WHERE name=$1 AND next_at>now()
                        """, name)
                        if remaining is None:
                            await run_scheduled_action(conn, name, interval, action)
                        delay = interval if remaining is None else remaining
                    finally:
                        await conn.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))", f"osa:{name}")
        except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
            LOG.warning("Scheduler %s status is unavailable", name)
        await asyncio.sleep(delay)


async def run_scheduled_action(conn, name, interval, action):
    await conn.execute("""
        INSERT INTO scheduler_status(name,state,started_at) VALUES ($1,'running',now())
        ON CONFLICT (name) DO UPDATE SET state='running',started_at=now(),next_at=NULL
    """, name)
    try:
        changed, detail = await action()
        state = "success" if changed else "idle"
    except asyncio.CancelledError:
        try:
            await conn.execute("""
                UPDATE scheduler_status SET state='error',detail='Задача остановлена',
                    finished_at=now(),next_at=now() WHERE name=$1
            """, name)
        except (asyncpg.PostgresError, OSError, asyncio.TimeoutError):
            LOG.warning("Cannot record scheduler %s shutdown", name)
        raise
    except (aiohttp.ClientError, asyncpg.PostgresError, OSError, RuntimeError,
            ValueError, asyncio.TimeoutError) as exc:
        state, detail = "error", (
            f"HTTP {exc.status}" if isinstance(exc, aiohttp.ClientResponseError)
            else f"{type(exc).__name__}: {exc}"
        )
        LOG.warning("Scheduler %s failed: %s", name, type(exc).__name__)
    await conn.execute("""
        UPDATE scheduler_status SET state=$2,detail=$3,finished_at=now(),
            last_success_at=CASE WHEN $2='success' THEN now() ELSE last_success_at END,
            next_at=now()+make_interval(secs=>$4)
        WHERE name=$1
    """, name, state, detail[:500], interval)


def osv_advisories(page):
    if not isinstance(page, dict) or not isinstance(page.get("vulns", []), list):
        raise ValueError("Некорректный ответ OSV")
    for advisory in page.get("vulns", []):
        if not isinstance(advisory, dict) or not isinstance(advisory.get("id"), str) or not advisory["id"]:
            raise ValueError("В ответе OSV есть запись без идентификатора")
        if not advisory.get("withdrawn"):
            yield advisory


def osv_page_token(page, seen_tokens):
    token = page.get("next_page_token", "")
    if not isinstance(token, str) or token in seen_tokens:
        raise ValueError("Некорректный или повторный токен страницы OSV")
    if token:
        seen_tokens.add(token)
    return token


async def query_osv(session, endpoint, ecosystem, package, version):
    query = {"package": {"ecosystem": ecosystem, "name": package}, "version": version}
    all_advisories = {}
    seen_tokens = set()
    while True:
        async with session.post(endpoint, json=query) as response:
            response.raise_for_status()
            page = await response.json()
        for advisory in osv_advisories(page):
            all_advisories[advisory["id"]] = advisory
        token = osv_page_token(page, seen_tokens)
        if not token:
            return list(all_advisories.values())
        query["page_token"] = token


async def cache_advisories(db, key, advisories):
    await db.execute("""
        INSERT INTO osv_cache(endpoint,ecosystem,package,version,advisories,expires_at)
        VALUES ($1,$2,$3,$4,$5::jsonb,now()+interval '6 hours')
        ON CONFLICT(endpoint,ecosystem,package,version) DO UPDATE
        SET advisories=$5::jsonb,expires_at=now()+interval '6 hours',refresh_after=NULL
    """, *key, json.dumps(advisories))


async def package_advisories(db, session, endpoint, ecosystem, package, version):
    key = (endpoint, ecosystem, package, version)
    cached = await db.fetchval("""
        UPDATE osv_cache SET used_at=now()
        WHERE endpoint=$1 AND ecosystem=$2 AND package=$3 AND version=$4 AND expires_at > now()
        RETURNING advisories
    """, *key)
    if cached is not None:
        return json.loads(cached)
    advisories = await query_osv(session, *key)
    await cache_advisories(db, key, advisories)
    await db.execute("""
        UPDATE osv_cache SET used_at=now() WHERE endpoint=$1 AND ecosystem=$2 AND package=$3 AND version=$4
    """, *key)
    return advisories


async def refresh_osv_cache(db, session, endpoint, ecosystem, vulnerability_feed):
    enabled = await setting(db, "feeds")
    if not (enabled.get(vulnerability_feed) or enabled.get("openssf")):
        return False, "Источники для этой экосистемы отключены"
    keys = await db.fetch("""
        SELECT package,version FROM osv_cache WHERE endpoint=$1 AND ecosystem=$2 AND expires_at<=now()
            AND (refresh_after IS NULL OR refresh_after<=now())
            AND used_at>now()-interval '7 days' ORDER BY expires_at LIMIT 8
    """, endpoint, ecosystem)
    await db.execute("DELETE FROM osv_cache WHERE endpoint=$1 AND ecosystem=$2 AND used_at<now()-interval '30 days'",
                     endpoint, ecosystem)
    refreshed = 0
    failed = 0
    for row in keys:
        key = (endpoint, ecosystem, row["package"], row["version"])
        try:
            advisories = await query_osv(session, *key)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            await db.execute("""
                UPDATE osv_cache SET refresh_after=now()+interval '30 minutes'
                WHERE endpoint=$1 AND ecosystem=$2 AND package=$3 AND version=$4 AND expires_at<=now()
            """, *key)
            failed += 1
            continue
        await cache_advisories(db, key, advisories)
        refreshed += 1
    if failed:
        raise RuntimeError(f"Обновлено записей: {refreshed}. Ошибок OSV: {failed}")
    return bool(refreshed), f"Обновлено записей: {refreshed}" if refreshed else "Нет активных просроченных записей"


async def store_events(db, rows, observation_ids=None, dates=None):
    kind, source, subject, version, repository, reference = zip(*rows)
    await db.execute("""
        WITH incoming AS (
            SELECT * FROM unnest($1::text[], $2::text[], $3::text[], $4::text[], $5::text[], $6::text[])
            WITH ORDINALITY AS t(kind,source,subject,version,repository,reference,ordinal)
        ), artifact AS (
            INSERT INTO scans(kind,source,subject,version)
            SELECT DISTINCT kind,source,subject,version FROM incoming ORDER BY 1,2,3,4
            ON CONFLICT (kind,source,subject,version) DO UPDATE SET observed_at=now()
            RETURNING id,kind,source,subject,version
        ), event AS (
            INSERT INTO events(scan_id,repository,image,reference,observation_id,date)
            SELECT a.id,t.repository,
                CASE WHEN t.kind='image' THEN t.source || '/' || t.subject || '@' || t.version END,
                t.reference, ($7::uuid[])[t.ordinal], ($8::timestamptz[])[t.ordinal]
            FROM incoming t JOIN artifact a USING(kind,source,subject,version)
            ON CONFLICT(observation_id) DO NOTHING
            RETURNING id
        )
        INSERT INTO states(event_id,state) SELECT id,'stored' FROM event
    """, kind, source, subject, version, repository, reference,
         observation_ids or [uuid.uuid4() for _ in rows],
         dates or [datetime.now(timezone.utc) for _ in rows])


async def claim(db, kind, worker, policy_evaluator=None):
    if kind == "image" and policy_evaluator is not None:
        await image_store.settle(db, policy_evaluator)
    async with db.acquire() as connection, connection.transaction():
        row = await connection.fetchrow("""
            SELECT s.id AS scan_id, s.kind, s.source, s.subject, s.version, e.id AS event_id,
                   e.attempts, e.phase, s.error,
                   ((s.state='done' AND s.updated_at > now()-interval '1 day') OR
                    (s.state='error' AND s.updated_at > now()-interval '1 minute'))
                       AND s.feed_config->'openssf'=f.value->'openssf'
                       AND CASE s.kind
                           WHEN 'maven' THEN s.feed_config->'osv_vuln'=f.value->'osv_vuln'
                           WHEN 'npm' THEN s.feed_config->'osv_npm'=f.value->'osv_npm'
                           WHEN 'pypi' THEN s.feed_config->'osv_pypi'=f.value->'osv_pypi'
                           WHEN 'go' THEN s.feed_config->'osv_go'=f.value->'osv_go'
                           WHEN 'gem' THEN s.feed_config->'osv_gem'=f.value->'osv_gem'
                           WHEN 'nuget' THEN s.feed_config->'osv_nuget'=f.value->'osv_nuget'
                           WHEN 'cargo' THEN s.feed_config->'osv_cargo'=f.value->'osv_cargo'
                           WHEN 'composer' THEN s.feed_config->'osv_composer'=f.value->'osv_composer'
                           WHEN 'image' THEN s.feed_config->'trivy_vuln'=f.value->'trivy_vuln'
                       END
                       AND (s.state='error' OR NOT (
                           coalesce((f.value->>'openssf')::boolean,true)
                           OR coalesce((f.value->>$2)::boolean,true)
                       )) AS reusable, s.state='done' AS result,
                   f.value AS feeds
            FROM events e JOIN scans s ON s.id=e.scan_id JOIN settings f ON f.key='feeds'
            WHERE s.kind=$1 AND e.phase IN ('stored','processing') AND e.lease_until<=now()
              AND (s.state <> 'running' OR e.phase='processing')
              AND (s.kind <> 'image' OR NOT EXISTS (
                  SELECT 1 FROM image_scan_leases l WHERE l.digest=s.version
                    AND l.lease_until>now() AND l.event_id<>e.id
              ))
            ORDER BY (e.phase='processing') DESC, e.date, e.id
            FOR UPDATE OF s,e SKIP LOCKED LIMIT 1
        """, kind, PACKAGE_FEEDS.get(kind,'trivy_vuln'))
        if row is None:
            return None
        if row['kind'] == 'image':
            acquired = await connection.fetchval("""
                INSERT INTO image_scan_leases(digest,event_id,lease_until)
                VALUES($1,$2,now()+interval '45 seconds')
                ON CONFLICT(digest) DO UPDATE SET event_id=EXCLUDED.event_id,lease_until=EXCLUDED.lease_until
                WHERE image_scan_leases.lease_until<=now() RETURNING true
            """, row['version'],row['event_id'])
            if not acquired:
                return None
            cached = await connection.fetchval("""
                SELECT true FROM image_results r JOIN settings t ON t.key='retention'
                WHERE r.digest=$1 AND r.scanned_at>now()-make_interval(days=>(t.value->>'image_days')::int)
            """, row['version'])
            if cached:
                await connection.execute('DELETE FROM image_scan_leases WHERE digest=$1 AND event_id=$2',row['version'],row['event_id'])
                return None
        if row["phase"] == "processing" and row["attempts"] >= 3:
            await finish_locked(connection, row, False, "Истекла аренда воркера")
            return None
        attempt = row["attempts"] + 1
        await connection.execute("""
            UPDATE events SET phase='processing', worker=$2, attempts=$3,
                lease_until=now()+interval '45 seconds' WHERE id=$1
        """, row["event_id"], worker, attempt)
        await connection.execute("INSERT INTO states(event_id,state) VALUES ($1,'processing')", row["event_id"])
        # Successful package attempts with active feeds always consult osv_cache:
        # a saved 24h scan must not hide a newer refresh or a 6h cache expiry.
        # This is local SCA, not a network download or Trivy per request.
        if row["kind"] != "image" and row["reusable"] and os.getenv("OSA_SCAN_EVERY_EVENT") != "1":
            await finish_locked(connection, row, row["result"], row["error"], reused=True)
            if row["result"] and policy_evaluator is not None:
                saved = await connection.fetchrow("SELECT findings,inventory FROM scans WHERE id=$1", row["scan_id"])
                await save_policy_evaluation(connection, row, json.loads(saved["findings"]),
                                             json.loads(saved["inventory"]), policy_evaluator)
            return None
        await connection.execute("""
            UPDATE scans SET state='running', attempts=$2, updated_at=now() WHERE id=$1
        """, row["scan_id"], attempt)
        return {**dict(row), "attempts": attempt, "feeds": json.loads(row["feeds"])}


async def finish_locked(db, row, success, error, findings=None, inventory=None, reused=False):
    if row['kind'] == 'image':
        await db.execute('DELETE FROM image_scan_leases WHERE digest=$1 AND event_id=$2',row['version'],row['event_id'])
    await db.execute("""
        UPDATE events SET phase='done', success=$2, error=$3, reused=$4 WHERE id=$1
    """, row["event_id"], success, error, reused)
    await db.execute("""
        INSERT INTO states(event_id,state,success,error) VALUES ($1,'done',$2,$3)
    """, row["event_id"], success, error)
    if not reused:
        feeds = row["feeds"] if isinstance(row["feeds"], str) else json.dumps(row["feeds"])
        await db.execute("""
            UPDATE scans SET state=CASE WHEN $2 THEN 'done' ELSE 'error' END,
                updated_at=now(), error=$3, findings=$4::jsonb, inventory=$5::jsonb,
                feed_config=$6::jsonb WHERE id=$1
        """, row["scan_id"], success, error, json.dumps(findings or []), json.dumps(inventory or []), feeds)
    if success and row['kind'] == 'image' and not reused:
        await image_store.save(db,row,findings or [],inventory or [])
    await db.execute("""
        INSERT INTO ingress_runs(run_id,analyzed,reused,failed)
        SELECT d.run_id,CASE WHEN $2 THEN 1 ELSE 0 END,CASE WHEN $3 THEN 1 ELSE 0 END,
               CASE WHEN $2 THEN 0 ELSE 1 END
        FROM events e JOIN download_components c ON c.observation_id=e.observation_id
        JOIN download_attempts d ON d.id=c.attempt_id WHERE e.id=$1 AND d.run_id IS NOT NULL
        ON CONFLICT(run_id) DO UPDATE SET analyzed=ingress_runs.analyzed+EXCLUDED.analyzed,
            reused=ingress_runs.reused+EXCLUDED.reused,failed=ingress_runs.failed+EXCLUDED.failed
    """,row['event_id'],success,reused)


async def heartbeat_lease(db, row):
    while True:
        await asyncio.sleep(10)
        async with db.acquire() as conn, conn.transaction():
            result = await conn.execute("""
                UPDATE events SET lease_until=now()+interval '45 seconds'
                WHERE id=$1 AND attempts=$2 AND phase='processing'
            """, row["event_id"], row["attempts"])
            if result != "UPDATE 1":
                raise RuntimeError("Scan lease lost")
            if row['kind'] == 'image':
                owned = await conn.execute("UPDATE image_scan_leases SET lease_until=now()+interval '45 seconds' WHERE digest=$1 AND event_id=$2",row['version'],row['event_id'])
                if owned != 'UPDATE 1':
                    raise RuntimeError('Digest lease lost')


async def save_policy_evaluation(db, row, findings, inventory, evaluator):
    policy = await db.fetchrow("SELECT revision,rules FROM policies ORDER BY revision DESC LIMIT 1")
    violations, matched = evaluator(findings, inventory, json.loads(policy["rules"]))
    await db.execute("""
        INSERT INTO policy_evaluations(event_id,scan_id,revision,violations,matched_policies,findings,inventory)
        VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,$7::jsonb) ON CONFLICT(event_id,revision) DO NOTHING
    """, row["event_id"], row["scan_id"], policy["revision"], violations, json.dumps(matched),
         json.dumps(findings), json.dumps(inventory))


async def complete_event(db, row, findings, inventory, error, policy_evaluator=None):
    async with db.acquire() as connection, connection.transaction():
        active = await connection.fetchval("""
            SELECT true FROM events WHERE id=$1 AND attempts=$2 AND phase='processing' FOR UPDATE
        """, row["event_id"], row["attempts"])
        if not active:
            return
        if row['kind'] == 'image' and not await connection.fetchval(
                'SELECT true FROM image_scan_leases WHERE digest=$1 AND event_id=$2 FOR UPDATE',
                row['version'],row['event_id']):
            return
        if error and row["attempts"] < 3:
            if row['kind'] == 'image':
                await connection.execute("UPDATE image_scan_leases SET lease_until=now()+interval '10 seconds' WHERE digest=$1 AND event_id=$2",row['version'],row['event_id'])
            await connection.execute("""
                UPDATE events SET lease_until=now()+interval '10 seconds', worker=NULL, error=$2 WHERE id=$1
            """, row["event_id"], error)
            return
        await finish_locked(connection, row, error is None, error, findings, inventory)
        if error is None and policy_evaluator is not None:
            await save_policy_evaluation(connection, row, findings, inventory, policy_evaluator)


async def track_feed(db, feed, success):
    try:
        await db.execute("""
            INSERT INTO feed_health(feed, checked_at, success) VALUES ($1,now(),$2)
            ON CONFLICT(feed) DO UPDATE SET checked_at=now(), success=$2, checks=feed_health.checks+1
        """, feed, success)
    except Exception:
        LOG.warning("Could not record feed status for %s", feed)


class ResourceSampler:
    def __init__(self):
        self.previous = None

    def sample(self):
        try:
            usage = dict(line.split() for line in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines())
            used = int(usage["usage_usec"])
            now = time.monotonic()
            previous, self.previous = self.previous, (used, now)
            cpu = round((used - previous[0]) / (now - previous[1]) / 1000) if previous else None
            memory = int(Path("/sys/fs/cgroup/memory.current").read_text())
            return cpu, memory
        except (OSError, ValueError, KeyError):
            return None, None


async def report_health(db, role, sampler, slots=0, status=None):
    cpu, memory = sampler.sample()
    await db.execute("""
        WITH heartbeat AS (
            INSERT INTO worker_health(worker,role,slots,cpu_mcores,memory_bytes,status)
            VALUES ($1,$2,$3,$4,$5,$6::jsonb)
            ON CONFLICT(worker) DO UPDATE SET seen_at=now(), slots=$3,cpu_mcores=$4,memory_bytes=$5,status=$6::jsonb
        )
        INSERT INTO resource_samples(worker,role,cpu_mcores,memory_bytes) VALUES ($1,$2,$4,$5)
    """, INSTANCE, role, slots, cpu, memory, json.dumps(status or {}))


async def kube_request(session, method, path, body=None):
    namespace = (KUBE / "namespace").read_text().strip()
    token = (KUBE / "token").read_text().strip()
    tls = ssl.create_default_context(cafile=str(KUBE / "ca.crt"))
    headers = {"Authorization": f"Bearer {token}", "Accept-Encoding": "identity"}
    if body is not None:
        headers["Content-Type"] = "application/merge-patch+json"
    url = "https://kubernetes.default.svc" + path.replace("{namespace}", namespace)
    async with session.request(method, url, headers=headers, ssl=tls, json=body,
                               timeout=aiohttp.ClientTimeout(total=4)) as response:
        response.raise_for_status()
        return await response.json()


SCALE_PATH = "/apis/apps/v1/namespaces/{namespace}/deployments/osa-image-worker/scale"


async def autoscale(db, session):
    idle_since = None
    while True:
        try:
            async with db.acquire() as connection, connection.transaction():
                if await connection.fetchval("SELECT pg_try_advisory_xact_lock(690319)"):
                    config = await setting(connection, "image_autoscale")
                    if config["enabled"]:
                        workload = await connection.fetchrow("""
                            SELECT count(*) FILTER (WHERE NOT processing) AS waiting,
                                   count(*) FILTER (WHERE processing) AS active
                            FROM (
                                SELECT bool_or(e.phase='processing') AS processing
                                FROM events e JOIN scans s ON s.id=e.scan_id
                                WHERE e.phase <> 'done' AND s.kind='image'
                                GROUP BY e.scan_id
                            ) AS pending_scans
                        """)
                        waiting, active = workload["waiting"], workload["active"]
                        if waiting or active:
                            idle_since = None
                        elif idle_since is None:
                            idle_since = time.monotonic()
                        if IN_CLUSTER:
                            scale = await kube_request(session, "GET", SCALE_PATH)
                            current = scale["spec"]["replicas"]
                        else:
                            current = await setting(connection, "image_workers")
                        target = min(config["max"], max(1, active + (waiting + 1) // 2))
                        if target < current <= config["max"] and (
                            idle_since is None or time.monotonic() - idle_since < 30
                        ):
                            target = current
                        if target != current:
                            if IN_CLUSTER:
                                await kube_request(session, "PATCH", SCALE_PATH, {
                                    "metadata": {"resourceVersion": scale["metadata"]["resourceVersion"]},
                                    "spec": {"replicas": target},
                                })
                            await save_setting(connection, "image_workers", target)
                            await connection.execute("""
                                INSERT INTO scaling_events(previous,target,waiting,active) VALUES ($1,$2,$3,$4)
                            """, current, target, waiting, active)
                            LOG.info("OCI scale %d -> %d (waiting=%d active=%d)", current, target, waiting, active)
                    else:
                        idle_since = None
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, asyncpg.PostgresError):
            LOG.exception("OCI autoscaling unavailable")
        await asyncio.sleep(2)


async def resource_history(db):
    rows = await db.fetch("""
        WITH buckets AS (
            SELECT date_bin(interval '5 seconds',date,timestamptz 'epoch') AS bucket, *
            FROM resource_samples WHERE date >= now()-interval '60 seconds'
        ), latest AS (
            SELECT DISTINCT ON (bucket,worker) * FROM buckets ORDER BY bucket,worker,date DESC
        )
        SELECT bucket::text AS date,role,sum(cpu_mcores) AS cpu_mcores,
            sum(memory_bytes)::bigint AS memory_bytes
        FROM latest GROUP BY bucket,role ORDER BY bucket,role
    """)
    return [dict(row) for row in rows]


async def cluster_metrics(session):
    for version in ("v1", "v1beta1"):
        try:
            data = await kube_request(session, "GET", f"/apis/metrics.k8s.io/{version}/namespaces/{{namespace}}/pods?labelSelector=app.kubernetes.io%2Fpart-of%3Dosa")
            return [{"name": item["metadata"]["name"], "containers": item["containers"],
                     "timestamp": item["timestamp"], "window": item["window"]} for item in data["items"]]
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            continue
    return None


async def statistics(db):
    rows = await db.fetch("""
        SELECT 'events' AS category, phase AS name, count(*) AS count FROM events GROUP BY phase
        UNION ALL SELECT 'scans', kind || ' / ' || state, count(*) FROM scans GROUP BY kind,state
        UNION ALL SELECT 'images', source, count(*) FROM scans WHERE kind='image' GROUP BY source
        UNION ALL SELECT 'components', p->>'type', count(DISTINCT (p->>'name',p->>'version'))
            FROM scans CROSS JOIN LATERAL jsonb_array_elements(inventory) p GROUP BY p->>'type'
        UNION ALL SELECT 'findings', (f->>'type') || ' / ' || (f->>'severity'), count(*)
            FROM scans CROSS JOIN LATERAL jsonb_array_elements(findings) f GROUP BY f->>'type', f->>'severity'
        UNION ALL SELECT 'findings_unique', (f->>'type') || ' / ' || (f->>'severity'),
            count(DISTINCT (f->>'id',f->>'type',f->>'component',f->>'version',f->>'source'))
            FROM scans CROSS JOIN LATERAL jsonb_array_elements(findings) f GROUP BY f->>'type', f->>'severity'
        UNION ALL SELECT 'advisory_ids', f->>'type', count(DISTINCT f->>'id')
            FROM scans CROSS JOIN LATERAL jsonb_array_elements(findings) f GROUP BY f->>'type'
    """)
    return [dict(row) for row in rows]


async def top(db):
    rows = await db.fetch("""
        WITH findings AS (
            SELECT f, CASE WHEN f->>'url' ~* '^https://' THEN f->>'url' END AS url
            FROM scans CROSS JOIN LATERAL jsonb_array_elements(findings) f
        ), groups AS (
            SELECT 'feeds' AS category, f->>'source' AS name,count(*) AS count,NULL::text AS url FROM findings GROUP BY 2
            UNION ALL SELECT 'components', f->>'component',count(*),NULL FROM findings WHERE f->>'type'='vulnerability' GROUP BY 2
            UNION ALL SELECT 'vulnerabilities',f->>'id',count(*),min(url) FROM findings WHERE f->>'type'='vulnerability' GROUP BY 2
            UNION ALL SELECT 'malware', (f->>'id') || ' / ' || (f->>'component'),count(*),min(url)
                FROM findings WHERE f->>'type'='malware' GROUP BY 2
        ), ranked AS (
            SELECT *,row_number() OVER(PARTITION BY category ORDER BY count DESC,name) AS position
            FROM groups
        )
        SELECT category,name,count,url FROM ranked WHERE position<=10 ORDER BY category, position
    """)
    latest = await db.fetch("""
        SELECT s.id,s.subject,s.version,CASE WHEN st.success THEN 'done' ELSE 'error' END AS state,
               st.date::text AS date
        FROM states st JOIN events e ON e.id=st.event_id JOIN scans s ON s.id=e.scan_id
        WHERE st.state='done' AND NOT e.reused ORDER BY st.date DESC,st.id DESC LIMIT 10
    """)
    return {"rankings": [dict(row) for row in rows], "latest": [dict(row) for row in latest]}


async def workers(db):
    active = await db.fetch("""
        SELECT e.worker,e.id,e.date::text AS date,e.attempts,s.kind,s.subject,s.version
        FROM events e JOIN scans s ON s.id=e.scan_id
        WHERE e.phase='processing' AND e.lease_until>now() AND e.worker IS NOT NULL
        ORDER BY e.id
    """)
    live = await db.fetch("""
        SELECT worker,role,slots,seen_at::text,cpu_mcores,memory_bytes,status,
               seen_at>now()-interval '25 seconds' AS online
        FROM worker_health WHERE seen_at>now()-interval '1 day' ORDER BY role,worker
    """)
    return {"active": [dict(row) for row in active], "instances": [
        {**dict(row), "status": json.loads(row["status"])} for row in live
    ]}
