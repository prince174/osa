"""Read-only WAL queue sampling; no payloads or credentials leave the pod."""
import json
import argparse
import os
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone

parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args();run=args.run
assert run.replace('-','').isalnum()
prefix = ['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster'/'osa-cross.yaml'),'-n','osa']
root = Path(__file__).resolve().parent/'ingress-runs'/run
code = '''import sqlite3,json,shutil; from pathlib import Path
root=Path('/var/lib/osa-spool'); counts={}
for path in root.glob('ingress-*.sqlite3'):
 conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)
 try: counts[path.name]=conn.execute('SELECT count(*) FROM outbox').fetchone()[0]
 finally: conn.close()
print(json.dumps({'pending':sum(counts.values()),'files':counts,'free_bytes':shutil.disk_usage(root).free}))
'''
with (root/'wal-samples.jsonl').open('a',encoding='utf-8',buffering=1) as output:
    while True:
        point = {'utc':datetime.now(timezone.utc).isoformat()}
        try:
            point.update(json.loads(subprocess.check_output(prefix+['exec','deploy/osa-proxy','--','python','-c',code],text=True,timeout=10)))
        except Exception as exc:
            point['error'] = type(exc).__name__
        output.write(json.dumps(point)+'\n')
        status = json.loads(subprocess.check_output(prefix+['get','pod','osa-load-'+run,'-o','json'],text=True))['status']['phase']
        if status in ('Succeeded','Failed'):
            break
        time.sleep(10)
print('WAL sampling completed',flush=True)
