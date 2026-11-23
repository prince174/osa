"""Disposable PG + controlled HTTP faults, then one real public WAR."""
import asyncio
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0, '/test/prototypes')


async def main():
    import aiohttp
    from aiohttp import web
    import asyncpg
    import jvm_inventory_pipeline as pipeline
    import jvm_inventory_store as store
    from jvm_archive_inventory import Limits
    for _ in range(60):
        try:
            first = await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=15)
            break
        except (OSError, asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    second = await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=15)
    await first.execute(store.SCHEMA)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf,'w') as archive:
        archive.writestr('META-INF/maven/org.example/fixture/pom.properties', 'groupId=org.example\nartifactId=fixture\nversion=1.0\n')
    blob = buf.getvalue()
    digest = 'sha256:'+hashlib.sha256(blob).hexdigest()
    requests = []
    async def serve(request):
        requests.append(request.path)
        if request.path=='/redirect.jar':
            raise web.HTTPFound('/fixture.jar')
        if request.path=='/error.jar':
            return web.Response(status=503)
        if request.path=='/encoded.jar':
            return web.Response(body=blob,headers={'Content-Encoding':'gzip'})
        if request.path=='/large.jar':
            response=web.StreamResponse()
            await response.prepare(request)
            await response.write(blob)
            await response.write_eof()
            return response
        return web.Response(body=blob)
    app=web.Application();app.router.add_get('/{name}',serve)
    runner=web.AppRunner(app);await runner.setup()
    site=web.TCPSite(runner,'127.0.0.1',0);await site.start()
    origin='http://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1])
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=50)) as session:
            for path, limit in [('/redirect.jar',Limits()),('/error.jar',Limits()),('/encoded.jar',Limits()),('/large.jar',Limits(archive_bytes=10)),('/fixture.jar',Limits(archive_bytes=10))]:
                try:
                    await pipeline.analyze(first,session,origin,path,'sha256:'+'a'*64,limit)
                except ValueError:
                    pass
                else:
                    raise AssertionError('HTTP failure/limit accepted: '+path)
            try:
                await pipeline.analyze(first,session,origin,'/fixture.jar','sha256:'+'a'*64)
            except ValueError as error:
                assert 'digest mismatch' in str(error)
            else:
                raise AssertionError('Wrong digest persisted')
            assert await first.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==0
            before=len(requests)
            answers=await asyncio.gather(pipeline.analyze(first,session,origin,'/fixture.jar',digest),pipeline.analyze(second,session,origin,'/fixture.jar',digest))
            assert sorted(r['reused'] for r in answers)==[False,True]
            assert len(requests)-before==1
            before=len(requests)
            assert (await pipeline.analyze(first,session,origin,'/error.jar',digest))['reused']
            assert len(requests)==before
            assert await first.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==1
            restricted=await pipeline.analyze(first,session,origin,'/fixture.jar',digest,Limits(entries=0))
            assert not restricted['reused'] and restricted['inventory']['status']=='partial'
            normal=await pipeline.analyze(second,session,origin,'/fixture.jar',digest)
            assert normal['reused'] and normal['inventory']['status']=='metadata_only'
            real_digest='sha256:74c3a02ad451a600844278b46f48a726feb7980b8dbdb6bb64724f0fdb41bf35'
            real=await pipeline.analyze(first,session,'https://repo.maven.apache.org','/maven2/org/apache/wicket/wicket-examples/9.18.0/wicket-examples-9.18.0.war',real_digest)
            assert not real['reused']
            assert len({r['purl'] for r in real['inventory']['components']})==67
            assert len(real['inventory']['archives_without_coordinates'])==12
            assert (await pipeline.analyze(second,session,origin,'/error.jar',real_digest))['reused']
            assert await store.load(second,real_digest,pipeline.parser_revision())==real['inventory']
            assert await first.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==3
            print(json.dumps({'pass':True,'real_war_digest':real_digest,'real_inventory':real['inventory'],
                'http_faults_rejected':True,'wrong_digest_not_persisted':True,'failed_cases_rows':0,
                'concurrent_miss_single_download':True,'cache_hit_without_http':True,'limits_cache_keys_isolated':True,'stored_results':3,
                'scope':'Disposable PG prototype only; no Nexus/application events/feed/GUI integration'}))
    finally:
        await runner.cleanup();await first.close();await second.close()


asyncio.run(main())
