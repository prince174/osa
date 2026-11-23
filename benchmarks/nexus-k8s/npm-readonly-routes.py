"""Regression check for npm service routes inside an OSA image."""

import asyncio

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import osa


async def main():
    seen = []

    async def service(request):
        seen.append((request.method, request.rel_url.raw_path, request.headers.get("If-None-Match")))
        if request.headers.get("If-None-Match") == '"service"':
            return web.Response(status=304, headers={"ETag": '"service"'})
        return web.json_response({"latest": "1.2.3"}, headers={"ETag": '"service"'})

    upstream = web.Application()
    for path in ("/-/ping", "/-/package/demo/dist-tags", "/-/package/@scope%2Fdemo/dist-tags"):
        upstream.router.add_get(path, service)

    previous = osa.NPM
    try:
        async with TestServer(upstream) as registry, aiohttp.ClientSession() as session:
            osa.NPM = str(registry.make_url("/")).rstrip("/")
            queue = osa.ObservationQueue(8)
            proxy = web.Application()
            proxy.router.add_get("/{path:.*}", osa.UpstreamProxy(session, queue).handle)
            async with TestClient(TestServer(proxy)) as client:
                for path in ("/-/ping", "/-/package/demo/dist-tags", "/-/package/@scope%2fdemo/dist-tags"):
                    async with await client.get("/npm" + path) as response:
                        assert response.status == 200
                        assert await response.json() == {"latest": "1.2.3"}
                        assert response.headers["ETag"] == '"service"'
                    async with await client.get("/npm" + path, headers={"If-None-Match": '"service"'}) as response:
                        assert response.status == 304 and not await response.read()
                    async with await client.head("/npm" + path) as response:
                        assert response.status == 200 and not await response.read()
                async with await client.post("/npm/-/package/demo/dist-tags") as response:
                    assert response.status == 405
            assert len(seen) == 9
            assert seen[6][1] == "/-/package/@scope%2Fdemo/dist-tags"
            assert queue.empty()
    finally:
        osa.NPM = previous
    print("PASS npm ping and dist-tags, scoped encoding, conditional GET, HEAD and observation queue")


if __name__ == "__main__":
    asyncio.run(main())
