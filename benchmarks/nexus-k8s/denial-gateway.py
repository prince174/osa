"""Isolated denial-response experiment. Never enable against production repos."""

import json
import os
from pathlib import Path

from aiohttp import web

DECISIONS = json.loads(Path('/test/decisions.json').read_text())


async def denied(request):
    key = 'npm' if '/osa-cross-npm/' in request.path else 'maven'
    decision = DECISIONS[key]
    explanation = 'OSA_DENIED ' + ' '.join(
        f'{key}={decision[key]}' for key in ('component', 'reason', 'policy', 'decision')
    )
    return web.json_response(
        {'error': explanation, 'reason': explanation},
        status=403,
        reason='Forbidden' if os.getenv('OSA_TEST_STANDARD_REASON') == '1' else explanation,
        headers={'Cache-Control': 'no-store'},
    )


app = web.Application()
app.router.add_get('/{path:.*}', denied)
web.run_app(app, port=8090)
