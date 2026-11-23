"""Run inside the OSA image with Python and aiohttp installed."""

import asyncio
import ast
from pathlib import Path

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import osa


async def main():
    signed_query = "key=%2f%30&sig=a%2bb"

    async def archive(request):
        status = 200 if request.rel_url.raw_query_string == signed_query else 403
        return web.Response(status=status, body=b"signed-archive-fixture")

    async def redirect(request):
        location = str(destination.make_url("/asset")) + "?" + signed_query
        return web.Response(status=302, headers={"Location": location})

    target = web.Application()
    target.router.add_get("/asset", archive)
    registry = web.Application()
    registry.router.add_get("/demo/-/demo-1.0.0.tgz", redirect)

    # Read literal settings from the normal proxy entry point.
    tree = ast.parse(Path(osa.__file__).read_text(encoding="utf-8"))
    session_call = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "ClientSession"
        and any(keyword.arg == "auto_decompress" for keyword in node.keywords)
    )
    settings = {
        keyword.arg: keyword.value.value for keyword in session_call.keywords
        if isinstance(keyword.value, ast.Constant)
    }
    original = osa.NPM
    try:
        async with TestServer(target) as destination, TestServer(registry) as upstream:
            osa.NPM = str(upstream.make_url("/")).rstrip("/")

            async def download(options):
                queue = osa.ObservationQueue(4)
                async with aiohttp.ClientSession(**options) as session:
                    proxy = web.Application()
                    proxy.router.add_get("/{path:.*}", osa.UpstreamProxy(session, queue).handle)
                    async with TestClient(TestServer(proxy)) as client:
                        async with await client.get("/npm/demo/-/demo-1.0.0.tgz") as response:
                            return response.status, await response.read(), queue.qsize()

            assert await download({"auto_decompress": False}) == (403, b"signed-archive-fixture", 0)
            assert await download(settings) == (200, b"signed-archive-fixture", 1)
    finally:
        osa.NPM = original
    print("PASS signed redirect preserved and successful archive observed")


if __name__ == "__main__":
    asyncio.run(main())
