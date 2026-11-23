"""Run inside the OSA image sharing a disposable PostgreSQL network namespace."""

import asyncio
import json
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp import web
from aiohttp.test_utils import TestServer

import osa


async def main():
    for _ in range(60):
        try:
            db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres', min_size=1)
            break
        except (OSError, asyncpg.CannotConnectNowError):
            await asyncio.sleep(0.25)
    else:
        raise RuntimeError('PostgreSQL unavailable')
    calls = []
    offline = False

    async def feed(request):
        queries = (await request.json())['queries']
        calls.append(queries)
        if offline:
            return web.Response(status=503)
        results = []
        for query in queries:
            if query['package']['purl'].endswith('@2'):
                results.append({})
            elif query.get('page_token'):
                results.append({'vulns': [{'id': 'MAL-TEST'}, {'id': 'CVE-TEST'}]})
            else:
                results.append({'next_page_token': 'page2'})
        return web.json_response({'results': results})

    app = web.Application()
    app.router.add_post('/', feed)
    async with db, aiohttp.ClientSession() as session, TestServer(app) as server:
        await db.execute(Path('/app/schema.sql').read_text())
        osa.OSV_BATCH = str(server.make_url('/'))
        inventory = [{'purl': f'pkg:npm/demo@{version}', 'name': 'demo', 'version': str(version)} for version in (1, 2)]
        initial = await osa.image_malware(session, inventory, db)
        assert [finding['id'] for finding in initial] == ['MAL-TEST']
        assert len(calls) == 2 and len(calls[0]) == 2 and len(calls[1]) == 1
        assert await db.fetchval('SELECT count(*) FROM osv_cache') == 2
        assert await db.fetchval("SELECT advisories::text FROM osv_cache WHERE package='pkg:npm/demo@2'") == '[]'
        offline = True
        assert await osa.image_malware(session, inventory, db) == initial
        assert len(calls) == 2
        await db.execute("UPDATE osv_cache SET expires_at=now()-interval '1 minute' WHERE package='pkg:npm/demo@1'")
        try:
            await osa.image_malware(session, inventory, db)
        except aiohttp.ClientResponseError as exc:
            assert exc.status == 503
        else:
            raise AssertionError('Outage hidden by stale cache')
        assert len(calls[-1]) == 1
        stored = await db.fetchval("SELECT advisories FROM osv_cache WHERE package='pkg:npm/demo@1'")
        assert json.loads(stored)[0]['id'] == 'MAL-TEST'
    print('PASS paginated OSV cache, empty responses, fresh offline hits, selective refresh and preserved stale data')


asyncio.run(main())
