"""Isolated PostgreSQL/API acceptance of repository identity and URL redaction."""
import asyncio
import json
import os
from pathlib import Path
import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient, TestServer
import osa

async def main():
    for _ in range(60):
        try:
            db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres', min_size=1)
            break
        except (OSError, asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute('TRUNCATE scans CASCADE')
        osa.INGRESS_REPOSITORIES = osa.parse_ingress_repositories(json.dumps([
            {'name':'unused','kind':'pypi','source':'https://pypi.org'},
            {'name':'shared','kind':'npm','source':'https://registry.example','path':'/repository/shared/'}]))
        for kind,source,reference in [
            ('npm','https://alice:secret-one@registry.example/private?token=secret-two#secret-three','/repository/shared/pkg'),
            ('npm','https://bob:secret-four@registry.example/other','/repository/shared/pkg'),
            ('maven','https://registry.example/maven','/repository/shared/a.jar'),
            ('pypi','https://pypi.org','relative.whl'),
            ('image','docker.io','/v2/library/test/manifests/latest')]:
            scan = await db.fetchval("INSERT INTO scans(kind,source,subject,version) VALUES($1,$2,$3,'1.0') RETURNING id",kind,source,reference)
            await db.execute("INSERT INTO events(scan_id,repository,reference) VALUES($1,$2,$3)",scan,'shared' if kind in ('npm','maven') else 'observed',reference)
        before = await db.fetchval('SELECT count(*) FROM events')
        async with aiohttp.ClientSession() as session, TestClient(TestServer(osa.admin_app(db,session))) as client:
            async with client.get('/api/repositories') as response:
                assert response.status == 401
            async with client.get('/api/repositories',headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                assert response.status == 200
                body = await response.text()
                routes = json.loads(body)['routes']
        assert all(secret not in body for secret in ('alice','bob','secret-one','secret-two','secret-three','secret-four','/private','/other'))
        shared = [r for r in routes if r['name']=='shared']
        assert len(shared)==2
        npm = next(r for r in shared if r['kind']=='npm')
        assert npm['downloads']==2 and npm['origins']==['configured','observed']
        assert npm['upstream']=='https://registry.example' and npm['paths']==['/repository/shared/']
        assert next(r for r in shared if r['kind']=='maven')['downloads']==1
        assert next(r for r in routes if r['name']=='unused')['downloads']==0
        unknown = next(r for r in routes if r['name']=='observed' and r['kind']=='pypi')
        assert unknown['path'] is None and unknown['paths']==[]
        assert next(r for r in routes if r['name']=='observed' and r['kind']=='image')['path']=='/v2/'
        assert await db.fetchval('SELECT count(*) FROM events')==before
        for raw in ('{}','[{"name":"x","kind":[],"source":"secret"}]',
                    '[{"name":"x","kind":"npm","source":"https://host","path":"/../x"}]'):
            try: osa.parse_ingress_repositories(raw)
            except ValueError as error: assert 'secret' not in str(error)
            else: raise AssertionError('Invalid config accepted')
        print(json.dumps({'pass':True,'separate_ecosystems':True,'source_secrets_redacted':True,
                          'configured_empty_and_observed_repositories':True,'no_invented_routes':True,
                          'api_auth_and_readonly':True,'routes':len(routes)}))
    finally:
        await db.close()

asyncio.run(main())
