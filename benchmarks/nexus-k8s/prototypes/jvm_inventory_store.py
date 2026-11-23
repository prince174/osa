"""Experimental immutable digest/parser inventory storage. Disposable DB tests only.

Not included in application schema or workers; feed evaluations need separate freshness.
"""
import hashlib
import json
import re

SCHEMA = """CREATE TABLE IF NOT EXISTS jvm_inventory_results_proto (
 digest text NOT NULL CHECK(digest ~ '^sha256:[0-9a-f]{64}$'),
 parser_revision text NOT NULL,
 payload_sha256 text NOT NULL,
 inventory jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(digest,parser_revision)
)"""


def validate_key(digest, revision):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
        raise ValueError('Invalid digest')
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,63}', revision):
        raise ValueError('Invalid parser revision')


def validate(digest, revision, result):
    validate_key(digest, revision)
    if (not isinstance(result, dict) or result.get('status') not in ('metadata_only', 'partial') or
            result.get('dependency_completeness') != 'unknown' or result.get('feeds_checked') is not False or
            not isinstance(result.get('components'), list) or not isinstance(result.get('issues'), list) or
            not isinstance(result.get('archives_without_coordinates'), list)):
        raise ValueError('Expected explicit metadata-only inventory with unknown coverage')
    canonical = json.dumps(result, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    return canonical, hashlib.sha256(canonical.encode()).hexdigest()


async def save(conn, digest, revision, result, before_commit=None):
    payload, checksum = validate(digest, revision, result)
    async with conn.transaction():
        # Both cache keys are immutable. Replays may not replace a prior inventory.
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))',
                           'osa:jvm-inventory-proto:' + digest + ':' + revision)
        previous = await conn.fetchrow('SELECT payload_sha256,inventory FROM jvm_inventory_results_proto WHERE digest=$1 AND parser_revision=$2', digest, revision)
        if previous:
            _, stored_checksum = validate(digest, revision, json.loads(previous['inventory']))
            if stored_checksum != previous['payload_sha256']:
                raise ValueError('Stored inventory checksum mismatch')
            if previous['payload_sha256'] != checksum:
                raise ValueError('Immutable inventory differs; use a new parser revision')
            return {'inserted': False, 'payload_sha256': checksum}
        await conn.execute('INSERT INTO jvm_inventory_results_proto(digest,parser_revision,payload_sha256,inventory) VALUES($1,$2,$3,$4::jsonb)',
                           digest, revision, checksum, payload)
        if before_commit is not None:
            await before_commit()
    return {'inserted': True, 'payload_sha256': checksum}


async def load(conn, digest, revision):
    validate_key(digest, revision)
    row = await conn.fetchrow('SELECT inventory,payload_sha256 FROM jvm_inventory_results_proto WHERE digest=$1 AND parser_revision=$2', digest, revision)
    if row is None:
        return None
    result = json.loads(row['inventory'])
    _, checksum = validate(digest, revision, result)
    if checksum != row['payload_sha256']:
        raise ValueError('Stored inventory checksum mismatch')
    return result
