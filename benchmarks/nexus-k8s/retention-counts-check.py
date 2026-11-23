"""Regression for honest cleanup status, using a disposable PostgreSQL only."""
import asyncio
import json
from pathlib import Path
import uuid

import asyncpg
import image_store


async def main():
    for _ in range(60):
        try:
            db = await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres', min_size=1)
            break
        except (OSError, asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Disposable PostgreSQL is unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        results = []
        # Neither case deletes a current result, event, service log or audit row.
        # They previously deleted data but returned changed=false and zero counts.
        version_id = uuid.uuid4()
        await db.execute("INSERT INTO image_result_versions(id,digest,scanned_at,findings,inventory,feeds) VALUES($1,$2,now()-interval '31 days','[]','[]','{}')",
                         version_id, 'sha256:'+'f'*64)
        changed, detail = await image_store.cleanup(db, manual=True)
        counts = json.loads(detail)
        assert changed and counts['image_versions'] == 1, (changed, counts)
        assert not await db.fetchval('SELECT true FROM image_result_versions WHERE id=$1', version_id)
        results.append(counts)
        attempt_id = uuid.uuid4()
        await db.execute("INSERT INTO download_attempts(id,date,uri,kind,source,subject,version,repository,resolved) VALUES($1,now()-interval '91 days','/fixture','npm','fixture','fixture','1.0.0','test',true)", attempt_id)
        changed, detail = await image_store.cleanup(db, manual=True)
        counts = json.loads(detail)
        assert changed and counts['download_attempts'] == 1, (changed, counts)
        assert not await db.fetchval('SELECT true FROM download_attempts WHERE id=$1', attempt_id)
        results.append(counts)
        changed, detail = await image_store.cleanup(db, manual=True)
        assert not changed and not any(json.loads(detail).values())
        print(json.dumps({'pass': True, 'isolated_version_cleanup': results[0],
                          'isolated_attempt_cleanup': results[1], 'empty_cleanup_changed': changed}))
    finally:
        await db.close()


asyncio.run(main())
