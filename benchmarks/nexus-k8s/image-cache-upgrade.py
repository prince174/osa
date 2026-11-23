"""Run seed with baked ingress-digest-v3, then verify with the new source/image."""
import asyncio
import json
import sys
from pathlib import Path

import asyncpg
import osa
import operations as ops
import image_store


async def main():
    db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1)
    digest = 'sha256:'+'d'*64
    event = ('image','docker.io','upgrade/test',digest,'upgrade','fixture')
    old_findings = [{'id':'MAL-UPGRADE','type':'malware','severity':'HIGH','component':'fixture','version':'1','source':'test'}]
    if sys.argv[1] == 'seed':
        await db.execute(Path('/app/schema.sql').read_text())
        await ops.store_events(db,[event,event])
        row = await ops.claim(db,'image','old',osa.evaluate_saved_policy)
        await ops.complete_event(db,row,old_findings,[],None,osa.evaluate_saved_policy)
        await ops.claim(db,'image','old',osa.evaluate_saved_policy)
        assert await db.fetchval("SELECT count(*) FROM events WHERE phase='done'") == 2
        assert await db.fetchval('SELECT count(*) FROM policy_evaluations WHERE image_digest=$1',digest) == 1
        print('PASS legacy cache and digest-referenced decision seeded')
    else:
        await db.execute(Path('/app/schema.sql').read_text())
        await db.execute(Path('/app/schema.sql').read_text())
        original = await db.fetchval('SELECT result_id FROM image_results WHERE digest=$1',digest)
        assert original and await db.fetchval('SELECT count(*) FROM image_result_versions') == 1
        await ops.store_events(db,[event])
        assert await ops.claim(db,'image','new',osa.evaluate_saved_policy) is None
        assert await db.fetchval('SELECT count(*) FROM policy_evaluations WHERE image_result_id=$1',original) == 1
        await db.execute("UPDATE image_results SET scanned_at=now()-interval '31 days'")
        await ops.store_events(db,[event])
        row = await ops.claim(db,'image','new',osa.evaluate_saved_policy)
        assert row
        await ops.complete_event(db,row,[],[],None,osa.evaluate_saved_policy)
        current = await db.fetchval('SELECT result_id FROM image_results WHERE digest=$1',digest)
        assert current != original
        assert json.loads(await db.fetchval('SELECT findings FROM image_result_versions WHERE id=$1',original)) == old_findings
        # Legacy decisions bind by digest and decision time, without rewriting every old event.
        historical = await db.fetchval("""
            SELECT (SELECT v.id FROM image_result_versions v WHERE v.digest=p.image_digest
                    AND v.scanned_at<=p.date ORDER BY v.scanned_at DESC LIMIT 1)
            FROM policy_evaluations p WHERE p.image_digest=$1 AND p.image_result_id IS NULL LIMIT 1
        """,digest)
        assert historical == original
        await db.execute("UPDATE image_result_versions SET scanned_at=now()-interval '31 days' WHERE id=$1",original)
        await image_store.cleanup(db,manual=True)
        assert await db.fetchval('SELECT count(*) FROM image_result_versions') == 2
        # Removing current results must not turn a completed report into an empty "clean" one.
        await db.execute("UPDATE image_results SET scanned_at=now()-interval '31 days'")
        await db.execute("UPDATE scans SET updated_at=now()-interval '31 days' WHERE version=$1",digest)
        await image_store.cleanup(db,manual=True)
        retired = await db.fetchrow('SELECT state,error,findings,inventory FROM scans WHERE version=$1',digest)
        print('Report after expiration:',json.dumps(dict(retired)))
        assert retired['state']=='error' and 'срок' in retired['error'].lower()
        print('PASS idempotent legacy upgrade, immutable historical evidence, new version on rescan and retention pins')
    await db.close()


asyncio.run(main())
