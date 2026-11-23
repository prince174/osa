"""Full repeated OCI pulls through ingress; UUID-by-UUID PostgreSQL reconciliation."""
import argparse
import asyncio
from array import array
import gzip
import hashlib
import json
import os
from pathlib import Path
import time
import uuid
from datetime import datetime, timezone

import aiohttp
import asyncpg


async def main(args):
    root = Path('/evidence') / args.run
    root.mkdir(parents=True, exist_ok=True)
    db = await asyncpg.create_pool(os.environ['DATABASE_URL'],min_size=1,max_size=3,command_timeout=300)
    count = args.count
    identifiers = bytearray(count*16)
    successful = bytearray(count)
    latency = array('f',[0])*count
    outcomes = {}
    errors = []
    next_attempt = 0
    completed = in_flight = peak = verified_bytes = http_requests = 0
    started = time.monotonic()
    start_utc = datetime.now(timezone.utc).isoformat()
    timeline = []
    leaf = f'/v2/{args.name}/manifests/{args.digest}'
    expected = args.digest.removeprefix('sha256:')
    feeds_before = [dict(r) for r in await db.fetch('SELECT feed,checks FROM feed_health')]

    async def sample():
        values = await db.fetchrow("SELECT registered,analyzed,reused,failed FROM ingress_runs WHERE run_id=$1",args.run)
        row = dict(values) if values else {"registered":0,"analyzed":0,"reused":0,"failed":0}
        row["processing"] = await db.fetchval("SELECT count(*) FROM events e JOIN download_components c ON c.observation_id=e.observation_id JOIN download_attempts d ON d.id=c.attempt_id WHERE e.phase='processing' AND d.run_id=$1",args.run)
        row["queued"] = max(0,row["registered"]-row["analyzed"]-row["failed"]-row["processing"])
        point = {'seconds':round(time.monotonic()-started,3),'completed':completed,'http_successes':outcomes.get('200',0),'http_failures':completed-outcomes.get('200',0),'in_flight':in_flight,**dict(row)}
        timeline.append(point)
        (root/'progress.json').write_text(json.dumps(point))
        print(json.dumps(point),flush=True)
        return point

    timeout = aiohttp.ClientTimeout(total=120,sock_connect=15,sock_read=90)
    connector = aiohttp.TCPConnector(limit=args.concurrency,limit_per_host=args.concurrency)
    async with aiohttp.ClientSession(timeout=timeout,connector=connector,auto_decompress=False) as client:
        async def get(path, digest=None, registration=False):
            nonlocal verified_bytes,http_requests
            async with client.get(args.entry.rstrip('/')+path,allow_redirects=False) as reply:
                body = await reply.read()
                http_requests += 1
                if reply.status != 200:
                    raise RuntimeError(f'HTTP {reply.status} at {path[:160]}: {body[:120]!r}')
                if digest and hashlib.sha256(body).hexdigest() != digest:
                    raise RuntimeError('Content SHA-256 mismatch')
                verified_bytes += len(body)
                request_id = reply.headers.get('X-OSA-Request-ID')
                if registration and request_id is None:
                    raise RuntimeError('Missing ingress correlation ID')
                return body,request_id

        async def worker():
            nonlocal next_attempt,completed,in_flight,peak
            while next_attempt < count:
                sequence = next_attempt
                next_attempt += 1
                before = time.monotonic()
                in_flight += 1
                peak = max(peak,in_flight)
                try:
                    body,key = await get(leaf+f'?osa_run={args.run}&osa_attempt={sequence}',expected,True)
                    identifiers[sequence*16:(sequence+1)*16] = uuid.UUID(key).bytes
                    manifest = json.loads(body)
                    for item in [manifest['config'],*manifest['layers']]:
                        digest = item['digest'].removeprefix('sha256:')
                        await get(f'/v2/{args.name}/blobs/sha256:{digest}',digest)
                    successful[sequence] = 1
                    outcomes['200'] = outcomes.get('200',0)+1
                except Exception as exc:
                    name = type(exc).__name__
                    outcomes[name] = outcomes.get(name,0)+1
                    if len(errors)<50:
                        errors.append({'attempt':sequence,'error':str(exc)[:500],'type':name})
                finally:
                    latency[sequence] = (time.monotonic()-before)*1000
                    in_flight -= 1
                    completed += 1

        jobs = [asyncio.create_task(worker()) for _ in range(args.concurrency)]
        complete = asyncio.gather(*jobs)
        while not complete.done():
            await asyncio.wait({complete}, timeout=10)
            if not complete.done():
                await sample()
        await complete
    download_seconds = time.monotonic()-started
    with gzip.open(root/'client-receipts.csv.gz','wt') as output:
        output.write('attempt,request_id,success,latency_ms\n')
        for i in range(count):
            output.write(f'{i},{uuid.UUID(bytes=bytes(identifiers[i*16:(i+1)*16]))},{successful[i]},{latency[i]:.3f}\n')
    (root/'http-result.json').write_text(json.dumps({'count':count,'outcomes':outcomes,'errors':errors,'download_seconds':download_seconds,'verified_bytes':verified_bytes,'http_requests':http_requests},indent=2))
    known_ids = sum(identifiers[i*16:(i+1)*16] != bytes(16) for i in range(count))
    deadline = time.monotonic()+max(600,count/100)
    while True:
        point = await sample()
        if point['registered'] >= known_ids and point['analyzed']+point['failed'] >= point['registered']:
            break
        if time.monotonic()>deadline:
            break
        await asyncio.sleep(5)
    seen = bytearray(count)
    missing = mismatched = duplicates = pending = wrong_digest = missing_states = 0
    async with db.acquire() as conn,conn.transaction(readonly=True):
        async for row in conn.cursor("""
            SELECT d.attempt_seq,d.id,e.phase,e.success,e.result_digest,
                EXISTS(SELECT 1 FROM states st WHERE st.event_id=e.id AND st.state='stored') AS stored,
                EXISTS(SELECT 1 FROM states st WHERE st.event_id=e.id AND st.state='done') AS done
            FROM download_attempts d LEFT JOIN events e ON e.observation_id=d.id
            WHERE d.run_id=$1
        """,args.run,prefetch=5000):
            seq = row['attempt_seq']
            if seq is None or not 0<=seq<count:
                mismatched += 1;continue
            if seen[seq]:
                duplicates += 1
            seen[seq] = 1
            if row['id'].bytes != identifiers[seq*16:(seq+1)*16]:
                mismatched += 1
            if row['phase'] != 'done' or not row['success']:
                pending += 1
            if row['result_digest'] != args.digest:
                wrong_digest += 1
            if not row['stored'] or not row['done']:
                missing_states += 1
    missing = count-sum(seen)
    missing_successful = sum(successful[i] and not seen[i] for i in range(count))
    times = sorted(latency)
    quantile = lambda q: round(times[min(count-1,int(count*q))],3)
    result = {'run':args.run,'started_utc':start_utc,'count':count,'concurrency':args.concurrency,
              'peak_in_flight':peak,'full_oci_pulls':True,'image':args.name+'@'+args.digest,
              'outcomes':outcomes,'errors':errors,'download_seconds':round(download_seconds,3),
              'total_seconds':round(time.monotonic()-started,3),'http_requests':http_requests,
              'verified_bytes':verified_bytes,'latency_ms':{'p50':quantile(.5),'p95':quantile(.95),'p99':quantile(.99),'max':quantile(1)},
              'reconciliation':{'missing':missing,'missing_successful':missing_successful,'mismatched_ids':mismatched,'duplicates':duplicates,
                                'pending':pending,'wrong_digest':wrong_digest,'missing_states':missing_states},
              'feeds_before':feeds_before,'feeds_after':[dict(r) for r in await db.fetch('SELECT feed,checks FROM feed_health')],
              'timeline':timeline,'pass':sum(successful)==count and not any([missing,mismatched,duplicates,pending,wrong_digest,missing_states])}
    (root/'result.json').write_text(json.dumps(result,indent=2))
    (root/'REPORT.md').write_text(f"# OCI ingress run {args.run}\n\nAttempts: {count}; successful complete OCI pulls: {sum(successful)}; concurrency: {peak}.\n\nSHA-256 verified bytes: {verified_bytes}; HTTP requests: {http_requests}.\n\np95: {quantile(.95)} ms; download time: {download_seconds:.3f} s.\n\nReconciliation: {json.dumps(result['reconciliation'])}.\n\nPASS: {result['pass']}. Digest results are reused; this is not a million Trivy executions.\n")
    print(json.dumps({k:v for k,v in result.items() if k!='timeline'}),flush=True)
    await db.close()
    if not result['pass']:
        raise SystemExit(1)


parser = argparse.ArgumentParser()
parser.add_argument('--entry',required=True)
parser.add_argument('--run',required=True)
parser.add_argument('--count',type=int,default=1000000)
parser.add_argument('--concurrency',type=int,default=48)
parser.add_argument('--name',default='library/hello-world')
parser.add_argument('--digest',default='sha256:d1a8d0a4eeb63aff09f5f34d4d80505e0ba81905f36158cc3970d8e07179e59e')
asyncio.run(main(parser.parse_args()))
