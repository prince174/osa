"""Experimental immutable PG evidence for invalid raw SQLite WAL envelopes."""
import hashlib
import json

SCHEMA="""CREATE TABLE IF NOT EXISTS jvm_wal_quarantine_proto (
 wal_id text PRIMARY KEY,original_created text NOT NULL,payload bytea NOT NULL,
 payload_sha256 text NOT NULL,reason text NOT NULL,evidence_sha256 text NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT now(),wal_acked_at timestamptz
);
CREATE INDEX IF NOT EXISTS jvm_quarantine_proto_ack_age ON jvm_wal_quarantine_proto(wal_acked_at) WHERE wal_acked_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS jvm_quarantine_proto_review_order ON jvm_wal_quarantine_proto(recorded_at DESC,wal_id ASC);
CREATE TABLE IF NOT EXISTS jvm_wal_tombstones_proto (
 wal_id text PRIMARY KEY,original_created text NOT NULL,payload_sha256 text NOT NULL,reason text NOT NULL,
 evidence_sha256 text NOT NULL,wal_acked_at timestamptz NOT NULL,purged_at timestamptz NOT NULL DEFAULT now()
);"""


def hashes(identity,created,payload,reason):
    digest=hashlib.sha256(payload).hexdigest()
    return digest,envelope_hash(identity,created,digest,reason)


def envelope_hash(identity,created,digest,reason):
    envelope=json.dumps({'wal_id':identity,'original_created':created,'payload_sha256':digest,'reason':reason},sort_keys=True,separators=(',',':'))
    return hashlib.sha256(envelope.encode()).hexdigest()


async def tombstone(conn,identity):
    row=await conn.fetchrow('SELECT * FROM jvm_wal_tombstones_proto WHERE wal_id=$1',identity)
    if row is None:return None
    if envelope_hash(row['wal_id'],row['original_created'],row['payload_sha256'],row['reason'])!=row['evidence_sha256']:
        raise ValueError('Corrupted quarantine tombstone')
    return dict(row)


async def load(conn,identity):
    row=await conn.fetchrow('SELECT * FROM jvm_wal_quarantine_proto WHERE wal_id=$1',identity)
    if row is None:return None
    payload=bytes(row['payload']);digest,evidence=hashes(row['wal_id'],row['original_created'],payload,row['reason'])
    if digest!=row['payload_sha256'] or evidence!=row['evidence_sha256']:
        raise ValueError('Corrupted WAL quarantine evidence')
    return {'wal_id':row['wal_id'],'original_created':row['original_created'],'payload':payload,
            'reason':row['reason'],'payload_sha256':digest,'recorded_at':row['recorded_at'].isoformat(),
            'wal_acked_at':row['wal_acked_at'].isoformat() if row['wal_acked_at'] is not None else None}


async def save(conn,identity,created,raw,reason):
    if reason not in ('invalid_job_json','invalid_job_or_identity'):raise ValueError('Invalid quarantine reason')
    payload=raw.encode('utf-8') if isinstance(raw,str) else bytes(raw)
    digest,evidence=hashes(identity,created,payload,reason)
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-quarantine-proto:'+identity)
        expired=await tombstone(conn,identity)
        if expired is not None:
            if expired['evidence_sha256']!=evidence:raise ValueError('Expired WAL identity has different evidence')
            return False  # A restored old spool must not resurrect an expired payload.
        inserted=await conn.fetchval('''INSERT INTO jvm_wal_quarantine_proto(wal_id,original_created,payload,payload_sha256,reason,evidence_sha256)
            VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING RETURNING wal_id''',identity,created,payload,digest,reason,evidence)
        if inserted is None:
            previous=await load(conn,identity)
            if (previous['original_created'],previous['payload_sha256'],previous['reason'])!=(created,digest,reason):
                raise ValueError('WAL identity already has different quarantine evidence')
            # A replay/restored spool proves the ID is present in WAL again.
            # Re-pin before committing intake; a prior ACK is no longer sufficient
            # to make this record a retention candidate until this copy is acked.
            await conn.execute('UPDATE jvm_wal_quarantine_proto SET wal_acked_at=NULL WHERE wal_id=$1',identity)
    return inserted is not None


async def record_ack(conn,identity,expected_payload_sha256):
    """Internal only: caller must already have committed deletion from local WAL."""
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-quarantine-proto:'+identity)
        exists=await conn.fetchval('SELECT wal_id FROM jvm_wal_quarantine_proto WHERE wal_id=$1 FOR UPDATE',identity)
        if exists is None:
            expired=await tombstone(conn,identity)
            if expired is None or expired['payload_sha256']!=expected_payload_sha256:raise ValueError('Quarantine record missing or fingerprint mismatch')
            return False
        previous=await load(conn,identity)
        if previous['payload_sha256']!=expected_payload_sha256:
            raise ValueError('Acknowledgement fingerprint mismatch')
        await conn.execute('UPDATE jvm_wal_quarantine_proto SET wal_acked_at=COALESCE(wal_acked_at,clock_timestamp()) WHERE wal_id=$1',identity)
    return previous['wal_acked_at'] is None


async def retention_candidates(conn,days=30,batch=100):
    """Read-only preview; unconfirmed ACKs are pinned, age starts at ACK not intake."""
    if type(days) is not int or not 1<=days<=3650 or type(batch) is not int or not 1<=batch<=1000:
        raise ValueError('Invalid quarantine retention preview')
    rows=await conn.fetch('''SELECT wal_id FROM jvm_wal_quarantine_proto WHERE wal_acked_at IS NOT NULL
        AND wal_acked_at<clock_timestamp()-make_interval(days=>$1) ORDER BY wal_acked_at,wal_id LIMIT $2''',days,batch)
    return [row['wal_id'] for row in rows]
