"""Disposable-only ABBA write-cost measurements; never changes a Kubernetes DB."""
import asyncio,json,time
from pathlib import Path
import asyncpg

N=20000
BATCH=2048

async def main():
    for _ in range(60):
        try:
            db=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres',command_timeout=120)
            break
        except (OSError,asyncpg.CannotConnectNowError):await asyncio.sleep(.25)
    else:raise RuntimeError('Disposable PostgreSQL unavailable')
    try:
        await db.execute(Path('/app/schema.sql').read_text())
        scan=await db.fetchval("INSERT INTO scans(kind,source,subject,version) VALUES('image','docker.io','library/write-fixture',$1) RETURNING id",'sha256:'+'a'*64)
        await db.execute(Path(__file__).with_name('prototypes').joinpath('repository-projection.sql').read_text())
        settings={key:await db.fetchval('SHOW '+key) for key in ('server_version','shared_buffers','synchronous_commit','fsync','work_mem')}
        cases=[];offset=0
        async def insert():
            nonlocal offset
            ids=[]
            for first in range(1,N+1,BATCH):
                last=min(N,first+BATCH-1)
                rows=await db.fetch("""INSERT INTO events(scan_id,repository,image,reference,phase,observation_id)
                  SELECT $1,'write-fixture','library/write-fixture@sha256:'||repeat('a',64),
                   '/v2/library/write-fixture/manifests/sha256:'||repeat('a',64)||'?attempt='||g,'stored',
                   ('e'||lpad(to_hex($4::int+g),31,'0'))::uuid FROM generate_series($2::int,$3::int) g RETURNING id""",scan,first,last,offset)
                ids.extend(r['id'] for r in rows)
            offset+=N
            return ids
        async def child_signature():
            return await db.fetchval("SELECT md5(string_agg(event_id::text||':'||ctid::text,',' ORDER BY event_id)) FROM repository_event_projection_proto")
        for operation in ('insert','phase'):
            for mode in ('baseline','projection','projection','baseline'):
                await db.execute('TRUNCATE events CASCADE')
                for action in ('insert','update'):
                    await db.execute('ALTER TABLE events ENABLE TRIGGER repository_projection_'+action+'_proto')
                if operation=='phase':
                    ids=await insert();signature=await child_signature()
                action='insert' if operation=='insert' else 'update'
                if mode=='baseline':await db.execute('ALTER TABLE events DISABLE TRIGGER repository_projection_'+action+'_proto')
                before=await db.fetchval('SELECT pg_current_wal_insert_lsn()::text')
                started=time.monotonic()
                if operation=='insert':ids=await insert()
                else:
                    for first in range(min(ids),max(ids)+1,BATCH):
                        await db.execute("UPDATE events SET phase='done',success=true,reused=true,result_digest=$3 WHERE id>=$1 AND id<$2",first,first+BATCH,'sha256:'+'a'*64)
                seconds=time.monotonic()-started
                wal=await db.fetchval('SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(),$1::text::pg_lsn)::bigint',before)
                count=await db.fetchval('SELECT count(*) FROM events');child=await db.fetchval('SELECT count(*) FROM repository_event_projection_proto')
                assert count==N and child==(0 if operation=='insert' and mode=='baseline' else N)
                unchanged=None
                if operation=='phase':
                    assert await db.fetchval("SELECT count(*) FROM events WHERE phase='done' AND success AND reused")==N
                    unchanged=await child_signature()==signature;assert unchanged
                cases.append({'operation':operation,'mode':mode,'rows':N,'batch_size':BATCH,'committed_batches':(N+BATCH-1)//BATCH,
                    'seconds':round(seconds,6),'rows_per_second':round(N/seconds,1),'database_wal_delta_bytes':wal,'projection_rows':child,'phase_child_ctids_unchanged':unchanged})
        for action in ('insert','update'):await db.execute('ALTER TABLE events ENABLE TRIGGER repository_projection_'+action+'_proto')
        await db.execute('TRUNCATE events CASCADE')
        assert await db.fetchval('SELECT count(*) FROM repository_event_projection_proto')==0
        print(json.dumps({'pass':True,'prototype_only':True,'synthetic_rows_inserted':8*N,'real_downloads':0,'settings':settings,'cases':cases,
            'phase_no_projection_row_rewrite':True,'production_throughput_slo_asserted':False}))
    finally:await db.close()

asyncio.run(main())
