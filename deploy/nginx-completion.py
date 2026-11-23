"""Tail tag response digests from a persistent Nginx log; checkpoint after OSA ack."""
import json
import os
from pathlib import Path
import sqlite3
import ssl
import time
import urllib.request

root = Path('/var/lib/osa-ingress')
root.mkdir(parents=True,exist_ok=True)
db = sqlite3.connect(root/'completion-offset.sqlite3')
db.execute('PRAGMA journal_mode=WAL')
db.execute('PRAGMA synchronous=FULL')
db.execute('CREATE TABLE IF NOT EXISTS checkpoints(file TEXT PRIMARY KEY, position INTEGER NOT NULL)')
db.commit()
context = ssl.create_default_context(cafile='/etc/nginx/osa-ca/ca.crt')
url = os.environ['OSA_COMPLETION_URL']
token = os.environ['OSA_INGRESS_TOKEN']
retention = None
automatic = False
last_config_attempt = 0
while True:
    try:
        if time.monotonic()-last_config_attempt>60:
            last_config_attempt = time.monotonic()
            config_request = urllib.request.Request(url.rsplit('/',1)[0]+'/ingress-settings',data=b'',method='POST',headers={'Authorization':'Bearer '+token})
            try:
                with urllib.request.urlopen(config_request,context=context,timeout=15) as reply:
                    config = json.load(reply)
                retention = int(config['log_days'])
                automatic = bool(config['enabled'])
            except Exception as exc:
                print('Retention settings retry: '+type(exc).__name__,flush=True)
        chosen = None
        for log in sorted(root.glob('tags-*.jsonl')):
            with db:
                db.execute('INSERT OR IGNORE INTO checkpoints VALUES(?,0)',(log.name,))
            position = db.execute('SELECT position FROM checkpoints WHERE file=?',(log.name,)).fetchone()[0]
            with log.open('rb') as source:
                source.seek(position)
                line = source.readline()
                end = source.tell()
            if line.endswith(b'\n'):
                chosen = log
                break
            if not line and automatic and retention is not None and log.stat().st_mtime < time.time() - retention*86400:
                log.unlink()  # Only fully acknowledged, old daily files; active files stay intact.
                with db:
                    db.execute('DELETE FROM checkpoints WHERE file=?',(log.name,))
        if chosen is None:
            time.sleep(.2)
            continue
        payload = json.loads(line)
        # Skip local requests that never passed registration (e.g. malformed client URI).
        if not payload.get('request_id'):
            with db:
                db.execute('UPDATE checkpoints SET position=? WHERE file=?',(end,chosen.name))
            continue
        request = urllib.request.Request(url,data=json.dumps(payload).encode(),method='POST',headers={
            'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        with urllib.request.urlopen(request,context=context,timeout=15) as response:
            if response.status != 204:
                raise RuntimeError('OSA did not acknowledge completion')
        with db:
            db.execute('UPDATE checkpoints SET position=? WHERE file=?',(end,chosen.name))
    except FileNotFoundError:
        time.sleep(.2)
    except Exception as exc:
        # Do not print URLs, request headers or credential-bearing exception messages.
        print('Completion delivery retry: '+type(exc).__name__,flush=True)
        time.sleep(1)
