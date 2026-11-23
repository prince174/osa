"""Digest-addressed image results and bounded PostgreSQL retention."""
import json
import uuid


async def settle(db, evaluator, observation_ids=None):
    async with db.acquire() as conn, conn.transaction():
        rows = await conn.fetch("""
            SELECT e.id AS event_id,e.scan_id,r.digest,r.findings,r.inventory,r.result_id
            FROM events e JOIN scans s ON s.id=e.scan_id
            JOIN image_results r ON r.digest=s.version
            JOIN settings t ON t.key='retention'
            WHERE s.kind='image' AND (e.phase='stored' OR (e.phase='processing' AND e.lease_until<=now()))
              AND ($1::uuid[] IS NULL OR e.observation_id=ANY($1))
              AND r.scanned_at > now()-make_interval(days=>(t.value->>'image_days')::int)
            ORDER BY e.id FOR UPDATE OF e SKIP LOCKED FOR SHARE OF r SKIP LOCKED LIMIT 2048
        """, observation_ids)
        if not rows:
            return 0
        policy = await conn.fetchrow('SELECT revision,rules FROM policies ORDER BY revision DESC LIMIT 1')
        rules = json.loads(policy['rules'])
        decisions = {}
        for row in rows:
            if row['digest'] not in decisions:
                decisions[row['digest']] = evaluator(json.loads(row['findings']), json.loads(row['inventory']), rules)
        ids = [r['event_id'] for r in rows]
        await conn.execute("UPDATE events SET phase='done',success=true,reused=true,error=NULL,result_digest=s.version FROM scans s WHERE events.scan_id=s.id AND events.id=ANY($1::bigint[])", ids)
        await conn.execute('DELETE FROM image_scan_leases WHERE event_id=ANY($1::bigint[])',ids)
        await conn.execute("INSERT INTO states(event_id,state,success) SELECT unnest($1::bigint[]),'done',true", ids)
        await conn.executemany("""
            INSERT INTO policy_evaluations(event_id,scan_id,revision,violations,matched_policies,image_digest,image_result_id)
            VALUES($1,$2,$3,$4,$5::jsonb,$6,$7) ON CONFLICT(event_id,revision) DO NOTHING
        """, [(r['event_id'],r['scan_id'],policy['revision'],decisions[r['digest']][0],
               json.dumps(decisions[r['digest']][1]),r['digest'],r['result_id']) for r in rows])
        # Keep the ordinary GUI scan report available, including cross-repository digest hits.
        await conn.execute("""
            UPDATE scans s SET state='done',findings=r.findings,inventory=r.inventory,
                feed_config=r.feeds,updated_at=r.scanned_at,error=NULL
            FROM image_results r WHERE s.id=ANY($1::bigint[]) AND s.version=r.digest AND s.state<>'running'
        """, list({r['scan_id'] for r in rows}))
        await conn.execute("""
            INSERT INTO ingress_runs(run_id,analyzed,reused)
            SELECT d.run_id,count(*),count(*) FROM events e
            JOIN download_components c ON c.observation_id=e.observation_id
            JOIN download_attempts d ON d.id=c.attempt_id
            WHERE e.id=ANY($1::bigint[]) AND d.run_id IS NOT NULL GROUP BY d.run_id
            ON CONFLICT(run_id) DO UPDATE SET analyzed=ingress_runs.analyzed+EXCLUDED.analyzed,
                reused=ingress_runs.reused+EXCLUDED.reused
        """, ids)
        return len(rows)


async def save(conn, row, findings, inventory):
    result_id = uuid.uuid4()
    feeds = row['feeds'] if isinstance(row['feeds'], str) else json.dumps(row['feeds'])
    await conn.execute('INSERT INTO image_result_versions(id,digest,findings,inventory,feeds) VALUES($1,$2,$3::jsonb,$4::jsonb,$5::jsonb)',result_id,row['version'],json.dumps(findings),json.dumps(inventory),feeds)
    await conn.execute("""
        INSERT INTO image_results(digest,findings,inventory,feeds,result_id)
        VALUES($1,$2::jsonb,$3::jsonb,$4::jsonb,$5)
        ON CONFLICT(digest) DO UPDATE SET scanned_at=now(),findings=EXCLUDED.findings,
            inventory=EXCLUDED.inventory,feeds=EXCLUDED.feeds,result_id=EXCLUDED.result_id
    """, row['version'], json.dumps(findings), json.dumps(inventory),feeds,result_id)
    await conn.execute('UPDATE events SET result_digest=$2 WHERE id=$1', row['event_id'],row['version'])


async def cleanup(db, manual=False):
    async with db.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('osa:retention-cleanup',0))")
        config = json.loads(await conn.fetchval("SELECT value FROM settings WHERE key='retention'"))
        if not config['enabled'] and not manual:
            return False, 'Очистка выключена'
        # Each call is bounded; repeated scheduler runs complete large backlogs.
        results = await conn.fetch("""
            DELETE FROM image_results WHERE digest IN (
              SELECT digest FROM image_results WHERE scanned_at<now()-make_interval(days=>$1)
              ORDER BY scanned_at LIMIT 1000 FOR UPDATE SKIP LOCKED) RETURNING digest
        """, config['image_days'])
        await conn.execute("""
            UPDATE scans SET state='error',error='Истёк срок хранения результата; новая загрузка запустит проверку',
                findings='[]',inventory='[]' WHERE kind='image' AND state<>'running'
              AND version=ANY($1::text[]) AND updated_at<now()-make_interval(days=>$2)
        """, [r['digest'] for r in results], config['image_days'])
        # Snapshot history has its own configured lifetime; active work is never removed.
        expired = await conn.fetch("""
            SELECT id FROM events WHERE phase='done' AND date<now()-make_interval(days=>$1)
            ORDER BY date LIMIT 1000 FOR UPDATE SKIP LOCKED
        """, config['event_days'])
        ids = [r['id'] for r in expired]
        await conn.execute('DELETE FROM policy_evaluations WHERE event_id=ANY($1::bigint[])',ids)
        await conn.execute('DELETE FROM states WHERE event_id=ANY($1::bigint[])',ids)
        await conn.execute('DELETE FROM download_components WHERE observation_id IN (SELECT observation_id FROM events WHERE id=ANY($1::bigint[]))',ids)
        await conn.execute('DELETE FROM events WHERE id=ANY($1::bigint[])',ids)
        versions_status = await conn.execute("""
            DELETE FROM image_result_versions WHERE id IN (
              SELECT v.id FROM image_result_versions v
              WHERE v.scanned_at<now()-make_interval(days=>$1)
                AND NOT EXISTS(SELECT 1 FROM image_results r WHERE r.result_id=v.id)
                AND NOT EXISTS(SELECT 1 FROM policy_evaluations p WHERE p.image_result_id=v.id)
                AND NOT EXISTS(SELECT 1 FROM policy_evaluations p WHERE p.image_result_id IS NULL AND p.image_digest=v.digest)
              ORDER BY v.scanned_at LIMIT 1000
            )
        """,config['image_days'])
        counts = {'images':len(results),'events':len(ids),
                  'image_versions':int(versions_status.split()[-1])}
        for table,key in [('service_logs','log_days'),('audit_log','audit_days')]:
            status = await conn.execute(f'DELETE FROM {table} WHERE id IN (SELECT id FROM {table} WHERE date<now()-make_interval(days=>$1) ORDER BY date LIMIT 5000)',config[key])
            counts[table] = int(status.split()[-1])
        attempts_status = await conn.execute("""DELETE FROM download_attempts WHERE id IN (
            SELECT id FROM download_attempts WHERE (resolved OR (kind='composer' AND error='composer_binding_missing'))
            AND date<now()-make_interval(days=>$1) ORDER BY date LIMIT 1000)""", config['event_days'])
        counts['download_attempts'] = int(attempts_status.split()[-1])
        return any(counts.values()), json.dumps(counts)
