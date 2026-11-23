"""Experimental bounded digest-verified download -> parse -> immutable PG store.

Caller must configure a trusted origin. Not part of the live worker or proxy path.
"""
import asyncio
from dataclasses import asdict
import hashlib
import json
import re
from urllib.parse import urlsplit
from jvm_archive_inventory import Limits
import jvm_parser_process
import jvm_inventory_store as store

REVISION = 'isolated-properties-v3'


def parser_revision(limits=Limits()):
    fingerprint=hashlib.sha256(json.dumps(asdict(limits),sort_keys=True).encode()).hexdigest()[:16]
    return REVISION+'-'+fingerprint


def validate_target(origin,path):
    target = urlsplit(origin)
    if (target.scheme not in ('http', 'https') or not target.hostname or target.username or target.password or
            target.path not in ('', '/') or target.query or target.fragment):
        raise ValueError('Expected configured HTTP(S) origin without credentials/path')
    if target.port is not None and target.port==0:
        raise ValueError('Artifact origin port must be 1-65535')
    if (not re.fullmatch(r'/[A-Za-z0-9._~/-]+', path) or
            any(part in ('', '.', '..') for part in path[1:].split('/'))):
        raise ValueError('Expected literal artifact path without redirects/query/traversal')


async def analyze(conn, session, origin, path, digest, limits=Limits()):
    revision=parser_revision(limits)
    store.validate_key(digest, revision)
    validate_target(origin,path)
    async with asyncio.timeout(60), conn.transaction():
        # Serialize the complete miss/fetch/parse/write path for this digest/parser.
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))',
                           'osa:jvm-inventory-proto:' + digest + ':' + revision)
        cached = await store.load(conn, digest, revision)
        if cached is not None:
            return {'reused': True, 'inventory': cached}
        chunks, size = [], 0
        async with session.get(origin.rstrip('/')+path, allow_redirects=False, auto_decompress=False,
                               headers={'Accept-Encoding':'identity'}) as response:
            if response.status != 200:
                raise ValueError('Artifact HTTP status '+str(response.status))
            if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError('Encoded HTTP artifact refused')
            if response.content_length is not None and response.content_length > limits.archive_bytes:
                raise ValueError('Artifact exceeds size limit')
            receipt={'http_status':response.status,'registration_status':response.headers.get('X-OSA-Registration-Status'),
                     'request_id':response.headers.get('X-OSA-Request-ID')}
            async for chunk in response.content.iter_chunked(64*1024):
                size += len(chunk)
                if size > limits.archive_bytes:
                    raise ValueError('Artifact exceeds size limit')
                chunks.append(chunk)
        blob = b''.join(chunks)
        if 'sha256:'+hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError('Artifact digest mismatch')
        result = await jvm_parser_process.parse(blob, digest, limits)
        await store.save(conn, digest, revision, result)
        return {'reused': False, 'inventory': result, 'download_receipt':receipt}
