"""Durable registration before Nexus, including Nexus cache hits."""
import asyncio
import json
import re
import uuid
from datetime import datetime
from urllib.parse import unquote, urlsplit, parse_qs, urlencode

from aiohttp import web
import durable_spool
import operations as ops
import image_store


COMPOSER_UNMAPPED = 'composer_binding_missing'


def composer_dist_path(path):
    return (isinstance(path,str) and bool(re.fullmatch(
        r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/legacy\.zip/[a-f0-9]{40}',path))
        and not any(p in ('.','..') for p in path.split('/')))


async def accept(request, journal, maven_subject, npm_subject, pypi_subject=None, go_subject=None, gem_subject=None, nuget_subject=None, cargo_subject=None, composer_subject=None):
    if request.headers.get('X-OSA-Method') != 'GET':
        return web.Response(status=204)
    uri = request.headers.get('X-OSA-URI', '')
    if len(uri) > 4096:
        raise web.HTTPBadRequest(text='URI too long')
    path = unquote(urlsplit(uri).path)
    kind = request.headers.get('X-OSA-Kind')
    repository = request.headers.get('X-OSA-Repository', 'ingress')
    source = request.headers.get('X-OSA-Source', '')
    unmapped = False
    if kind == 'image':
        match = re.fullmatch(r'/v2/([a-z0-9/_.-]+)/manifests/([A-Za-z0-9_:.-]+)', path)
        if not match:
            return web.Response(status=204)
        subject, version = match.groups()
        if source != 'docker.io':
            raise web.HTTPBadRequest(text='Unsupported registry source')
    elif kind in ('maven', 'npm', 'pypi', 'go', 'gem', 'nuget', 'cargo', 'composer'):
        if kind=='composer' and source.rstrip('/')!='https://codeload.github.com':
            raise web.HTTPBadRequest(text='Unsupported Composer dist source')
        relative = re.sub(r'^/repository/[^/]+/', '', path)
        parser = {'maven':maven_subject,'npm':npm_subject,'pypi':pypi_subject,'go':go_subject,'gem':gem_subject,'nuget':nuget_subject,'cargo':cargo_subject,'composer':composer_subject}[kind]
        coordinates = parser(relative) if parser else None
        if not coordinates:
            if kind=='composer' and composer_dist_path(relative):
                subject, version, unmapped = '', '', True
            else:
                return web.Response(status=204)
        else:
            subject, version = coordinates
    else:
        return web.Response(status=204)
    try:
        attempt_id = str(uuid.UUID(request.headers['X-OSA-Request-ID']))
    except (ValueError, KeyError) as exc:
        raise web.HTTPBadRequest(text='Invalid request ID') from exc
    payload = {'attempt_id':attempt_id,'event':[kind,source,subject,version,repository,uri],
               'tag': kind == 'image' and not re.fullmatch(r'sha256:[a-f0-9]{64}', version)}
    if unmapped:
        payload['unmapped'] = True
    query = parse_qs(urlsplit(uri).query)
    run = query.get('osa_run', [''])[0]
    seq = query.get('osa_attempt', [''])[0]
    payload['run_id'] = run if re.fullmatch(r'[A-Za-z0-9_-]{1,64}',run) else None
    payload['seq'] = int(seq) if re.fullmatch(r'[0-9]{1,9}',seq) else None
    # Component coordinates do not need arbitrary query strings or signed URL credentials.
    safe_query = {}
    if payload['run_id'] is not None:
        safe_query['osa_run'] = payload['run_id']
    if payload['seq'] is not None:
        safe_query['osa_attempt'] = payload['seq']
    payload['event'][5] = urlsplit(uri).path + ('?'+urlencode(safe_query) if safe_query else '')
    try:
        if isinstance(journal,durable_spool.BatchWriter):
            await journal.append(payload)
        else:
            await asyncio.to_thread(journal.put_many, [payload])
    except durable_spool.SpoolUnavailable as exc:
        raise web.HTTPServiceUnavailable(text='Durable ingress storage unavailable') from exc
    return web.Response(status=204)


async def record(db, journal, evaluator):
    async def deliver(rows):
        async with db.acquire() as conn, conn.transaction():
            incoming = [(uuid.UUID(p['attempt_id']),datetime.fromisoformat(date),p['event'][5],
                         *p['event'][:5],p.get('run_id'),p.get('seq')) for _,date,p in rows]
            added = await conn.fetch("""
                INSERT INTO download_attempts(id,date,uri,kind,source,subject,version,repository,run_id,attempt_seq)
                SELECT * FROM unnest($1::uuid[],$2::timestamptz[],$3::text[],$4::text[],$5::text[],
                                    $6::text[],$7::text[],$8::text[],$9::text[],$10::bigint[])
                ON CONFLICT(id) DO NOTHING RETURNING run_id
            """,*map(list,zip(*incoming)))
            unmapped = [uuid.UUID(p['attempt_id']) for _,_,p in rows if p.get('unmapped')]
            if unmapped:
                await conn.execute("""UPDATE download_attempts SET error=$2
                    WHERE id=ANY($1::uuid[]) AND kind='composer' AND NOT resolved AND subject='' AND version=''""",unmapped,COMPOSER_UNMAPPED)
            direct = [(date,p) for _,date,p in rows if not p['tag'] and not p.get('unmapped')]
            if direct:
                ids = [uuid.UUID(p['attempt_id']) for _,p in direct]
                await ops.store_events(conn,[p['event'] for _,p in direct],ids,
                                       [datetime.fromisoformat(date) for date,_ in direct])
                await conn.executemany('INSERT INTO download_components VALUES($1,$1) ON CONFLICT DO NOTHING',[(key,) for key in ids])
                await conn.execute('UPDATE download_attempts SET resolved=true WHERE id=ANY($1::uuid[])',ids)
            counts = {}
            for item in added:
                if item['run_id']:
                    counts[item['run_id']] = counts.get(item['run_id'],0)+1
            if counts:
                await conn.executemany('INSERT INTO ingress_runs(run_id,registered) VALUES($1,$2) ON CONFLICT(run_id) DO UPDATE SET registered=ingress_runs.registered+EXCLUDED.registered',list(counts.items()))
        await image_store.settle(db,evaluator)
    await durable_spool.drain('ingress',journal.root,deliver)


async def accept_completion(request, journal):
    try:
        data = await request.json()
        key = str(uuid.UUID(data['request_id']))
        status = data['status']
        digest = data.get('digest', '')
        if type(status) is not int or not 100 <= status <= 599 or not isinstance(digest,str):
            raise ValueError('Invalid completion')
        if digest and not re.fullmatch(r'sha256:[a-f0-9]{64}',digest):
            raise ValueError('Invalid digest')
    except (ValueError,KeyError,TypeError) as exc:
        raise web.HTTPBadRequest(text='Invalid download completion') from exc
    try:
        await asyncio.to_thread(journal.put_many,[{'request_id':key,'status':status,'digest':digest}])
    except durable_spool.SpoolUnavailable as exc:
        raise web.HTTPServiceUnavailable(text='Durable completion storage unavailable') from exc
    return web.Response(status=204)


async def record_completions(db, journal, evaluator):
    async def deliver(rows):
        async with db.acquire() as conn, conn.transaction():
            for _,_,payload in rows:
                key = uuid.UUID(payload['request_id'])
                row = await conn.fetchrow('SELECT * FROM download_attempts WHERE id=$1 FOR UPDATE',key)
                if row is None:
                    raise RuntimeError('Waiting for durable registration delivery')
                digest, status = payload['digest'],payload['status']
                if row['kind'] != 'image':
                    continue
                if row['response_digest'] and row['response_digest'] != digest:
                    await conn.execute("UPDATE download_attempts SET error='Conflicting delivered digests' WHERE id=$1",key)
                    continue
                if status == 200 and digest:
                    observation = key if row['version'] == digest else uuid.uuid5(key,digest)
                    await ops.store_events(conn,[(row['kind'],row['source'],row['subject'],digest,row['repository'],row['uri'])],[observation],[row['date']])
                    await conn.execute('INSERT INTO download_components VALUES($1,$2) ON CONFLICT DO NOTHING',key,observation)
                    await conn.execute('UPDATE download_attempts SET resolved=true,error=NULL,response_digest=$2,response_status=$3 WHERE id=$1',key,digest,status)
                else:
                    await conn.execute('UPDATE download_attempts SET resolved=$2,error=$3,response_status=$4 WHERE id=$1',key,status!=200,'Missing delivered manifest digest' if status==200 else f'Download HTTP {status}',status)
        await image_store.settle(db,evaluator)
    await durable_spool.drain('completions',journal.root,deliver)
