"""A completed artifact body must have a durable event, even without PostgreSQL."""
import asyncio
import os
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import osa


async def main():
    with tempfile.TemporaryDirectory() as directory:
        os.environ['OSA_SPOOL_DIR'] = directory
        queue = osa.ObservationSpool()
        app = web.Application()
        app.router.add_get('/demo/-/demo-1.0.0.tgz', lambda r: web.Response(body=b'package' * 100000))
        original = osa.NPM
        try:
            async with TestServer(app) as upstream, aiohttp.ClientSession() as session:
                osa.NPM = str(upstream.make_url('/')).rstrip('/')
                proxy = web.Application()
                proxy.router.add_get('/{path:.*}', osa.UpstreamProxy(session, queue).handle)
                async with TestClient(TestServer(proxy)) as client:
                    async with await client.get('/npm/demo/-/demo-1.0.0.tgz') as response:
                        assert await response.read() == b'package' * 100000
                        assert queue.qsize() == 1
                    os.environ['OSA_SPOOL_RESERVE_BYTES'] = str(10**30)
                    try:
                        async with await client.get('/npm/demo/-/demo-1.0.0.tgz') as response:
                            await response.read()
                    except (aiohttp.ClientPayloadError, aiohttp.ServerDisconnectedError):
                        pass
                    else:
                        raise AssertionError('An unsaved event must not acknowledge a complete download')
                    assert queue.qsize() == 1
        finally:
            osa.NPM = original
            os.environ.pop('OSA_SPOOL_RESERVE_BYTES', None)
            queue.journal.close()
    print('PASS body completion follows disk commit; disk reserve aborts incomplete download')


asyncio.run(main())
