"""Stop/start an entire own PostgreSQL, preserve named data/WAL volumes and recover jobs."""
import json
from pathlib import Path
import subprocess
import time
import uuid

base=Path(__file__).resolve().parent
directory=base/'ingress-runs/jvm-pg-outage-20261121-a';directory.mkdir(exist_ok=False)
suffix=uuid.uuid4().hex[:8];label='jvm-pg-outage-20261121'
pg='osa-jvm-outage-pg-'+suffix;data='osa-jvm-outage-data-'+suffix;spool='osa-jvm-outage-spool-'+suffix
containers=[];volumes=[]
def docker(*args,check=True):return subprocess.run(['docker',*args],capture_output=True,text=True,check=check)
def command(script,mode,network=True,wal=False):
    return ['--network','container:'+pg if network else 'none','--cpus','1','--memory','256m',
        '-v',str(base)+':/test:ro','-v',str(directory)+':/evidence:ro',*(['-v',spool+':/spool'] if wal else []),
        '--entrypoint','python','osa-proxy:ingress-digest-v32','/test/'+script,mode]
def client(mode):return json.loads(docker('run','--rm',*command('jvm-restart-check.py',mode)).stdout)
def wait_pg():
    for _ in range(100):
        if docker('exec',pg,'pg_isready','-U','postgres',check=False).returncode==0:return
        time.sleep(.1)
    raise RuntimeError('Own PG not ready')
def worker(name,mode):
    name='osa-jvm-outage-'+name+'-'+suffix
    docker('run','-d','--name',name,'--label','osa.test='+label,*command('jvm-restart-check.py',mode));containers.append(name);return name
def terminal(name):
    for _ in range(200):
        state=json.loads(docker('inspect',name).stdout)[0]['State']
        if not state['Running']:
            logs=docker('logs',name,check=False);(directory/(name+'.log')).write_text(logs.stdout+logs.stderr)
            assert state['ExitCode']==0,logs.stderr
            return json.loads(logs.stdout.strip().splitlines()[-1])
        time.sleep(.1)
    raise RuntimeError('Own worker failed to settle')

try:
    for name in (data,spool):
        docker('volume','create','--label','osa.test='+label,name);volumes.append(name)
    docker('run','--rm','--user','0','-v',spool+':/spool','--entrypoint','chown','osa-proxy:ingress-digest-v32','10001:10001','/spool')
    docker('run','-d','--name',pg,'--label','osa.test='+label,'--cpus','2','--memory','384m',
        '-e','POSTGRES_HOST_AUTH_METHOD=trust','-v',data+':/var/lib/postgresql/data','postgres:17-alpine');containers.append(pg)
    wait_pg();seed=client('--init')
    envelope=json.loads(docker('run','--rm',*command('jvm-outage-helper.py','--dump')).stdout)
    envelope['request_id']=str(uuid.uuid4());envelope['trusted_ingress']['receipt']['request_id']=uuid.uuid4().hex
    (directory/'envelope.json').write_text(json.dumps(envelope)+'\n')
    held=worker('held','--outage-hold')
    for _ in range(100):
        if 'PRECOMMIT_READY' in docker('logs',held,check=False).stdout:break
        time.sleep(.1)
    else:raise RuntimeError('Worker never reached precommit')
    before=client('--status');assert before['snapshots']==before['links']==0
    started=time.monotonic();docker('stop','--time','1',pg)
    assert not json.loads(docker('inspect',pg).stdout)[0]['State']['Running']
    failed=terminal(held);assert failed['state'] in ('deferred','lease_lost','retry')
    offline=json.loads(docker('run','--rm',*command('jvm-outage-helper.py','--put',network=False,wal=True)).stdout)
    assert offline['pending']==1
    if time.monotonic()-started<3:time.sleep(3-(time.monotonic()-started))
    downtime=round(time.monotonic()-started,3)
    docker('start',pg);wait_pg()
    restored=client('--status');assert restored['snapshots']==restored['links']==0 and restored['jobs'][0]['attempts']==1
    drained=json.loads(docker('run','--rm',*command('jvm-outage-helper.py','--drain',wal=True)).stdout)
    assert drained=={'before':1,'pending':0,'jobs':2}
    first=terminal(worker('recovered','--once'));second=terminal(worker('buffered','--once'))
    assert first['state']==second['state']=='done' and first['attempt']==2 and second['attempt']==1
    final=client('--status');assert final['snapshots']==final['links']==2 and all(row['state']=='done' for row in final['jobs'])
    proof={'pass':True,'stop_to_start_window_seconds':downtime,'worker_during_outage':failed,
        'offline_wal_writer':offline,'post_restart_drainer':drained,'old_attempt':first['attempt'],'buffered_attempt':second['attempt'],
        'before':before,'restored':restored,'final':final,
        'scope':'Own full PostgreSQL stop/start + named data/WAL volumes; synthetic cached jobs, no live workloads/network feeds'}
    (directory/'result.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps({k:v for k,v in proof.items() if k not in ('before','restored','final')}))
finally:
    for name in reversed(containers):
        metadata=json.loads(docker('inspect',name).stdout)[0];assert metadata['Config']['Labels'].get('osa.test')==label
        docker('stop',name);docker('rm',name)
    for name in reversed(volumes):
        metadata=json.loads(docker('volume','inspect',name).stdout)[0];assert metadata['Labels'].get('osa.test')==label
        docker('volume','rm',name)
    (directory/'cleanup.json').write_text(json.dumps({'own_containers':containers,'own_volumes':volumes,'removed':True})+'\n')
