"""Read-only PostgreSQL proof of digest reuse for a completed OCI run."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run', required=True)
args = parser.parse_args()
assert re.fullmatch(r'[A-Za-z0-9-]{1,44}', args.run)
base = Path(__file__).resolve().parent
directory = base / 'ingress-runs' / args.run
result = json.loads((directory / 'result.json').read_text(encoding='utf-8'))
assert result['pass'] and result['full_oci_pulls']
digest = result['image'].split('@', 1)[1]
command = ['kubectl', '--kubeconfig', str(Path(os.environ['TEMP']) / 'osa-cross-cluster/osa-cross.yaml'), '-n', 'osa']
assert subprocess.check_output(command + ['config', 'current-context'], text=True).strip() == 'kind-osa-cross'
pods = json.loads(subprocess.check_output(command + ['get', 'pods', '-l', 'app=osa-proxy', '-o', 'json'], text=True))
ready = [p for p in pods['items'] if not p['metadata'].get('deletionTimestamp') and
         any(c['type'] == 'Ready' and c['status'] == 'True' for c in p['status'].get('conditions', []))]
assert len(ready) == 1
script = '''import asyncio,json,os,sys
import asyncpg
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  async with db.transaction(readonly=True):
   row=await db.fetchrow("""SELECT count(*) AS events,
    count(*) FILTER(WHERE e.reused) AS reused,
    count(*) FILTER(WHERE e.phase='done' AND e.success) AS done,
    count(*) FILTER(WHERE e.result_digest<>$2 OR e.result_digest IS NULL) AS wrong_digest,
    count(*) FILTER(WHERE EXISTS(SELECT 1 FROM states s WHERE s.event_id=e.id AND s.state='processing')) AS processing_events
    FROM download_attempts d JOIN events e ON e.observation_id=d.id WHERE d.run_id=$1""",sys.argv[1],sys.argv[2])
   cached=await db.fetchrow("""SELECT digest,result_id::text,scanned_at::text,
    jsonb_array_length(findings) AS findings,jsonb_array_length(inventory) AS components
    FROM image_results WHERE digest=$1""",sys.argv[2])
   retention=await db.fetchval("SELECT value FROM settings WHERE key='retention'")
   print(json.dumps({'counts':dict(row),'cached_result':dict(cached) if cached else None,'retention':json.loads(retention)}))
 finally: await db.close()
asyncio.run(main())
'''
completed = subprocess.run(command + ['exec', '-i', ready[0]['metadata']['name'], '--', 'python', '-', args.run, digest],
                           input=script, capture_output=True, text=True, encoding='utf-8', timeout=180)
if completed.returncode:
    raise RuntimeError(completed.stderr)
proof = json.loads(completed.stdout)
counts = proof['counts']
assert counts['events'] == counts['done'] == result['count']
assert counts['wrong_digest'] == 0 and proof['cached_result']['digest'] == digest
assert counts['reused'] + counts['processing_events'] == counts['events']
proof.update(run=args.run, count=result['count'], passed=True,
             processing_events_note='Events that entered a scanner lease; not a count of successful Trivy processes')
(directory / 'digest-reuse.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
