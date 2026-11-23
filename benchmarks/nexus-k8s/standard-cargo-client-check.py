"""Pinned disposable Cargo fetch -> two named Nexus raw proxies -> PG; no crate code run."""
import json,os,subprocess,tomllib
from pathlib import Path

root=Path(__file__).resolve().parent
c=['kubectl','--kubeconfig',str(Path(os.environ['TEMP'])/'osa-cross-cluster/osa-cross.yaml'),'-n','osa']
assert subprocess.check_output(c+['config','current-context'],text=True).strip()=='kind-osa-cross'
pod=next(p['metadata']['name'] for p in json.loads(subprocess.check_output(c+['get','pods','-l','app=osa-proxy','-o','json'],text=True))['items'] if not p['metadata'].get('deletionTimestamp'))
def inside(source):
    r=subprocess.run(c+['exec','-i',pod,'--','python','-'],input=source,capture_output=True,text=True,timeout=180)
    assert r.returncode==0,'Read-only PostgreSQL acceptance failed: '+r.stdout[-1500:]
    return json.loads(r.stdout)
start=inside('''import asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL']);print(json.dumps(await db.fetchval('SELECT clock_timestamp()::text')));await db.close()
asyncio.run(main())''')
image='rust@sha256:ee9b9f2ebd8741e4ecf1ade08918e492d642c4e625be481bb7b7954b89e9d504'
script='''set -eu
mkdir -p /tmp/osa-cargo/project/src /tmp/osa-cargo/project/.cargo
cd /tmp/osa-cargo/project
printf '%s\n' '[package]' 'name="osa-cargo-acceptance"' 'version="0.1.0"' 'edition="2021"' '[dependencies]' 'time="=0.1.44"' > Cargo.toml
printf '%s\n' '' > src/lib.rs
cat > .cargo/config.toml <<'EOF'
[source.crates-io]
replace-with="test-nexus"
[source.test-nexus]
registry="sparse+http://127.0.0.1:31550/repository/osa-cross-cargo-index/"
EOF
cargo --version >&2
cargo fetch --target x86_64-unknown-linux-musl
cat Cargo.lock
'''
command=['docker','run','--rm','-i','--name','osa-cargo-standard-v23','--label','osa.test=cargo-standard-v23',
    '--cpus','1','--memory','768m','--network','container:osa-nexus-e2e-control-plane','-e','CARGO_HOME=/tmp/osa-cargo/home',image,'sh','-s']
r=subprocess.run(command,input=script.encode('utf-8'),capture_output=True,timeout=300)
r.stdout=r.stdout.decode('utf-8');r.stderr=r.stderr.decode('utf-8')
directory=root/'ingress-runs/cargo-20261120-a';directory.mkdir(exist_ok=True)
(directory/'cargo-fetch.log').write_text(r.stderr,encoding='utf-8')
assert r.returncode==0,'Cargo fetch failed: '+r.stderr[-2000:]
lock=tomllib.loads(r.stdout);time_package=next(p for p in lock['package'] if p['name']=='time')
assert time_package['version']=='0.1.44' and time_package['checksum']=='6db9e6914ab8b1ae1c260a4ae7a49b6c5611b40328a735b21862567685e73255'
(directory/'Cargo.lock').write_text(r.stdout,encoding='utf-8')
source='START='+repr(start)+'''\nimport asyncio,asyncpg,os,json
async def main():
 db=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  for _ in range(120):
   rows=await db.fetch("""SELECT a.id::text,a.kind,a.subject,a.version,a.resolved,e.phase,e.success,s.id AS scan_id,s.state
    FROM download_attempts a LEFT JOIN download_components c ON c.attempt_id=a.id LEFT JOIN events e ON e.observation_id=c.observation_id
    LEFT JOIN scans s ON s.id=e.scan_id WHERE a.date>=$1::text::timestamptz AND a.repository='osa-cross-cargo'""",START)
   if rows and all(r['phase']=='done' and r['state']=='done' for r in rows):break
   await asyncio.sleep(1)
  assert rows and all(r['resolved'] and r['success'] and r['state']=='done' and r['kind']=='cargo' for r in rows)
  assert sum(r['subject']=='time' and r['version']=='0.1.44' for r in rows)==1
  assert len({r['id'] for r in rows})==len(rows)
  assert await db.fetchval("SELECT count(*) FROM download_attempts WHERE date>=$1::text::timestamptz AND repository='osa-cross-cargo-index'",START)==0
  print(json.dumps([dict(row) for row in rows]))
 finally:await db.close()
asyncio.run(main())'''
rows=inside(source)
for row in rows:
    assert any(p['name']==row['subject'] and p['version']==row['version'] and p.get('checksum') for p in lock['package'])
evidence={'pass':True,'standard_cargo_fetch':True,'image':image,'target':'x86_64-unknown-linux-musl','database_rows':rows,
    'lock_packages':lock['package'],'stderr':r.stderr,'crate_code_executed':False,'scope':'Temporary project/CARGO_HOME inside removed container; only fetch, no build/run, anonymous sparse raw fallback, not native Nexus Cargo'}
(directory/'standard-cargo-client.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps({'pass':True,'registered_crate_downloads':len(rows),'time_scan_id':next(r['scan_id'] for r in rows if r['subject']=='time')}))
