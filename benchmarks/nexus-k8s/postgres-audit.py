"""Integration check against an empty disposable PostgreSQL database."""

import asyncio
import json
import logging
import os
from pathlib import Path

import aiohttp
import asyncpg
from aiohttp.test_utils import TestClient, TestServer

import osa
import operations as ops
from db_logging import database_logs


async def main():
    for _ in range(60):
        try:
            db = await asyncpg.create_pool("postgresql://postgres@127.0.0.1/postgres", min_size=1, max_size=4)
            break
        except (OSError, asyncpg.CannotConnectNowError):
            await asyncio.sleep(0.25)
    else:
        raise RuntimeError("PostgreSQL unavailable")
    async with db:
        schema = Path("/app/schema.sql").read_text()
        await db.execute(schema)
        await db.execute(schema)
        rules = [{"name": "No malware", "enabled": True, "kind": "malware"}]
        await db.execute("INSERT INTO policies(rules) VALUES($1::jsonb)", json.dumps(rules))
        event = ("npm", "fixture", "demo", "1.0", "npm-registry", "demo/-/demo-1.0.tgz")
        await ops.store_events(db, [event])
        row = await ops.claim(db, "npm", "test", osa.evaluate_saved_policy)
        findings = [{"id": "MAL-TEST", "type": "malware", "severity": "UNKNOWN"}]
        inventory = [{"name": "demo", "version": "1.0", "purl": "pkg:npm/demo@1.0"}]
        await ops.complete_event(db, row, findings, inventory, None, osa.evaluate_saved_policy)
        await ops.store_events(db, [event])
        assert await ops.claim(db, "npm", "test", osa.evaluate_saved_policy) is None
        assert await db.fetchval("SELECT count(*) FROM policy_evaluations WHERE violations=1") == 2
        await db.execute("UPDATE scans SET findings='[]'::jsonb,inventory='[]'::jsonb WHERE id=$1", row["scan_id"])
        snapshots = await db.fetch("SELECT findings,inventory FROM policy_evaluations")
        assert all(json.loads(item["findings"]) == findings and json.loads(item["inventory"]) == inventory
                   for item in snapshots)
        assert await db.fetchval("SELECT count(*) FROM audit_log WHERE entity='policy_evaluations'") == 2
        assert await db.fetchval("SELECT count(*) FROM pg_trigger WHERE tgname='osa_audit'") == 6
        os.environ["OSA_ADMIN_TOKEN"] = "temporary-test-token-with-more-than-32-characters"
        logging.getLogger().setLevel(logging.INFO)
        async with database_logs(db, "test"):
            logging.getLogger("osa").warning("URL https://example.invalid/path?token=private")
            logging.getLogger("osa").warning("credential %s", os.environ["OSA_ADMIN_TOKEN"])
            logging.getLogger("osa").warning("URL https://user:opaque-password@example.invalid/path")
        logs = await db.fetch("SELECT message FROM service_logs")
        assert len(logs) == 4
        assert all("opaque-password" not in r["message"] for r in logs)
        assert all(os.environ["OSA_ADMIN_TOKEN"] not in r["message"] and "token=private" not in r["message"] for r in logs)
        async with aiohttp.ClientSession() as session, TestClient(TestServer(osa.admin_app(db, session))) as client:
            headers = {"Authorization": "Bearer " + os.environ["OSA_ADMIN_TOKEN"]}
            async with await client.get("/api/reports/" + str(row["scan_id"]), headers=headers) as response:
                report = await response.json()
                assert len(report["policy_history"]) == 2
                assert report["policy_history"][0]["matched_policies"] == ["No malware"]
            for path in ("logs", "audit"):
                async with await client.get("/api/" + path, headers=headers) as response:
                    page = await response.json()
                    assert response.status == 200 and page
                async with await client.get("/api/" + path + "?before=" + str(page[0]["id"]), headers=headers) as response:
                    older = await response.json()
                    assert response.status == 200 and older == page[1:]
                async with await client.get("/api/" + path + "?before=invalid", headers=headers) as response:
                    assert response.status == 400
                async with await client.get("/api/" + path) as response:
                    assert response.status == 401
    print("PASS migrations, policy history, audit, redacted logs and authenticated APIs")


asyncio.run(main())
