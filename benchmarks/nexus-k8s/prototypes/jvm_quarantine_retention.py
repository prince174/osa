"""Default-off bounded payload purge; permanent metadata tombstones prevent resurrection."""
import jvm_wal_quarantine as quarantine


async def cleanup(conn,enabled=False,days=30,batch=100,max_verify_bytes=16*1024*1024,before_delete=None):
    if type(enabled) is not bool or type(days) is not int or not 1<=days<=3650 or type(batch) is not int or not 1<=batch<=1000 or type(max_verify_bytes) is not int or not 1<=max_verify_bytes<=64*1024*1024:
        raise ValueError('Invalid quarantine retention configuration')
    counts={'purged':0,'active_skipped':0,'corrupt_skipped':0,'budget_skipped':0,'verified_bytes':0}
    if not enabled:return {'state':'disabled',**counts}
    async with conn.transaction():
        if not await conn.fetchval("SELECT pg_try_advisory_xact_lock(hashtextextended('osa:jvm-quarantine-retention-proto',0))"):
            return {'state':'busy',**counts}
        rows=await conn.fetch('''SELECT wal_id,octet_length(payload) AS bytes FROM jvm_wal_quarantine_proto
            WHERE wal_acked_at IS NOT NULL AND wal_acked_at<clock_timestamp()-make_interval(days=>$1)
            ORDER BY wal_acked_at,wal_id LIMIT $2 FOR UPDATE SKIP LOCKED''',days,batch)
        for row in rows:
            identity=row['wal_id']
            if not await conn.fetchval('SELECT pg_try_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-quarantine-proto:'+identity):
                counts['active_skipped']+=1;continue
            if not await conn.fetchval('SELECT wal_acked_at<clock_timestamp()-make_interval(days=>$2) FROM jvm_wal_quarantine_proto WHERE wal_id=$1',identity,days):continue
            if row['bytes']>max_verify_bytes-counts['verified_bytes']:
                counts['budget_skipped']+=1;continue
            counts['verified_bytes']+=row['bytes']
            try:
                saved=await quarantine.load(conn,identity)
                prior=await quarantine.tombstone(conn,identity)
                sha=quarantine.envelope_hash(identity,saved['original_created'],saved['payload_sha256'],saved['reason'])
                if prior is not None and prior['evidence_sha256']!=sha:raise ValueError('Tombstone conflict')
            except ValueError:
                counts['corrupt_skipped']+=1;continue
            await conn.execute('''INSERT INTO jvm_wal_tombstones_proto(wal_id,original_created,payload_sha256,reason,evidence_sha256,wal_acked_at)
                SELECT wal_id,original_created,payload_sha256,reason,evidence_sha256,wal_acked_at FROM jvm_wal_quarantine_proto WHERE wal_id=$1 ON CONFLICT DO NOTHING''',identity)
            if before_delete is not None:await before_delete()
            await conn.execute('DELETE FROM jvm_wal_quarantine_proto WHERE wal_id=$1',identity)
            counts['purged']+=1
    return {'state':'complete',**counts}
