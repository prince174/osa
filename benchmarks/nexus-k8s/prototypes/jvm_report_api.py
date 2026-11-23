"""Experimental authenticated read-only API for immutable JVM evidence snapshots.

Not mounted in the live OSA admin app. Reading a historical report is not a rescan.
"""
import hmac
import json
import uuid
from pathlib import Path
from aiohttp import web
import jvm_evaluation_store as snapshots
import jvm_ingress_link as ingress_links


def app(pool, token, viewer=False, linked_ingress=False, review_quarantine=False):
    if not isinstance(token,str) or len(token)<32 or not token.isprintable():
        raise ValueError('Expected explicit prototype API token')
    expected=('Bearer '+token).encode()
    @web.middleware
    async def guard(request, handler):
        public_asset=viewer and request.path in ('/','/viewer.js','/viewer.css')
        if not public_asset and not hmac.compare_digest(request.headers.get('Authorization','').encode(),expected):
            return web.json_response({'error':'unauthorized'},status=401,headers={'Cache-Control':'no-store'})
        try:response=await handler(request)
        except web.HTTPException as error:response=error
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        return response
    async def report(request):
        try:
            identity=uuid.UUID(request.match_info['id'])
        except ValueError:
            return web.json_response({'error':'invalid_request_id'},status=400)
        try:
            async with pool.acquire() as connection, connection.transaction(isolation='repeatable_read',readonly=True):
                saved=await snapshots.load(connection,identity)
                linked=await ingress_links.load(connection,identity) if linked_ingress and saved else None
        except ValueError:
            return web.json_response({'error':'evidence_integrity_error','usable_as_safety_decision':False},status=409)
        if saved is None:
            return web.json_response({'error':'snapshot_not_found'},status=404)
        body={'mode':'observation','historical_snapshot':True,'freshness_checked':False,
              'dependency_completeness':'unknown','usable_as_safety_decision':False,'snapshot':saved,'download_registration':linked}
        encoded=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        if len(encoded)>2*1024*1024:
            return web.json_response({'error':'report_response_limit'},status=413)
        return web.Response(body=encoded,content_type='application/json',charset='utf-8')
    application=web.Application(middlewares=[guard])
    application.router.add_get('/api/jvm/reports/{id}',report)
    if review_quarantine:
        import jvm_quarantine_review
        jvm_quarantine_review.install(application,pool)
    if viewer:
        for route,name in (('/','jvm_report_viewer.html'),('/viewer.js','jvm_report_viewer.js'),('/viewer.css','jvm_report_viewer.css')):
            async def asset(request, name=name):
                return web.FileResponse(Path(__file__).with_name(name))
            application.router.add_get(route,asset)
    return application
