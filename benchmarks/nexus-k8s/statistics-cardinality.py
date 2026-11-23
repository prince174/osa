"""Distinct statistical counts across targets and scans, preserving raw records."""
import asyncio
import json
import os
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient,TestServer
import osa


async def main():
    for _ in range(60):
        try:
            db=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable database unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        first={'id':'CVE-A','type':'vulnerability','component':'fixture','version':'1','source':'Trivy','severity':'HIGH','target':'one'}
        second={**first,'target':'two'}
        other={**first,'id':'CVE-B'}
        version={**first,'version':'2'}
        source={**first,'source':'OSV'}
        for index,findings in enumerate([[first,second],[first,other],[version,source]]):
            await db.execute("INSERT INTO scans(kind,source,subject,version,state,findings) VALUES('image','fixture','fixture',$1,'done',$2::jsonb)",str(index),json.dumps(findings))
        original=await db.fetchval("SELECT jsonb_agg(findings ORDER BY id)::text FROM scans")
        os.environ['OSA_ADMIN_TOKEN']='stats-fixture-'+'x'*40
        async with aiohttp.ClientSession() as session,TestClient(TestServer(osa.admin_app(db,session))) as client:
            async with client.get('/api/statistics') as response:assert response.status==401
            async with client.get('/api/statistics',headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']}) as response:
                assert response.status==200
                data=await response.json()
        values={(r['category'],r['name']):r['count'] for r in data}
        assert values['findings','vulnerability / HIGH']==6
        assert values['findings_unique','vulnerability / HIGH']==4
        assert values['advisory_ids','vulnerability']==2
        assert await db.fetchval("SELECT jsonb_agg(findings ORDER BY id)::text FROM scans")==original
        print(json.dumps({'pass':True,'raw_records':6,'unique_component_advisories':4,'distinct_ids':2,
                          'cross_target_and_cross_scan_deduplication':True,'version_source_distinct':True,
                          'admin_only':True,'stored_findings_unchanged':True}))
    finally:await db.close()


asyncio.run(main())
