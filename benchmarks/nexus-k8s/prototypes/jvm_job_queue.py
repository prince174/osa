"""Experimental PG queue: current state plus append-only transitions and lease fencing."""
import json
import uuid
from urllib.parse import urlsplit
import jvm_inventory_store as inventories
import jvm_ingress_link as links
import jvm_inventory_pipeline as pipeline

SCHEMA="""CREATE TABLE IF NOT EXISTS jvm_jobs_proto (
 id uuid PRIMARY KEY,payload jsonb NOT NULL,payload_sha256 text NOT NULL,
 state text NOT NULL CHECK(state IN ('stored','processing','done','dead')),
 attempts integer NOT NULL DEFAULT 0,max_attempts integer NOT NULL,
 token uuid,worker text,lease_until timestamptz,available_at timestamptz NOT NULL DEFAULT now(),error text,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS jvm_job_states_proto (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,job_id uuid NOT NULL REFERENCES jvm_jobs_proto(id),
 state text NOT NULL,attempt integer NOT NULL,created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS jvm_jobs_proto_pending ON jvm_jobs_proto(state,available_at,lease_until);
"""


class StaleLease(RuntimeError):pass


def validate_job(job):
    if (not isinstance(job,dict) or set(job)!= {'version','kind','request_id','origin','path','digest','source','trusted_ingress'} or
            type(job['version']) is not int or job['version']!=1 or job['kind']!='jvm'):
        raise ValueError('Invalid job schema')
    if any(not isinstance(job[key],str) for key in ('request_id','origin','path','digest','source')):
        raise ValueError('Job identifiers/targets must be strings')
    identity=uuid.UUID(str(job['request_id']));inventories.validate_key(job['digest'],'queue-v1')
    pipeline.validate_target(job['origin'],job['path'])
    source=urlsplit(job['source'])
    if source.query or source.fragment:raise ValueError('Invalid feed endpoint')
    pipeline.validate_target(source.scheme+'://'+source.netloc,source.path or '/')
    trusted=job['trusted_ingress']
    if (not isinstance(trusted,dict) or set(trusted)!= {'origin','path','receipt'} or
            not isinstance(trusted['receipt'],dict) or set(trusted['receipt'])!= {'http_status','registration_status','request_id'}):
        raise ValueError('Invalid trusted ingress schema')
    if (not isinstance(trusted['origin'],str) or not isinstance(trusted['path'],str) or
            type(trusted['receipt']['http_status']) is not int or
            not isinstance(trusted['receipt']['request_id'],str)):
        raise ValueError('Invalid trusted ingress field types')
    pipeline.validate_target(trusted['origin'],trusted['path'])
    links.prepare(identity,job['digest'],trusted['origin'],trusted['path'],trusted['receipt'])
    payload,sha=links.checksum(job)
    if len(payload.encode())>64*1024:raise ValueError('Job exceeds size limit')
    return identity,payload,sha


async def enqueue(conn,job,max_attempts=3):
    if type(max_attempts) is not int or not 1<=max_attempts<=10:
        raise ValueError('Invalid JVM job')
    identity,payload,sha=validate_job(job)
    async with conn.transaction():
        inserted=await conn.fetchval('''INSERT INTO jvm_jobs_proto(id,payload,payload_sha256,state,max_attempts)
            VALUES($1,$2::jsonb,$3,'stored',$4) ON CONFLICT DO NOTHING RETURNING id''',identity,payload,sha,max_attempts)
        if inserted:
            await conn.execute("INSERT INTO jvm_job_states_proto(job_id,state,attempt) VALUES($1,'stored',0)",identity)
        else:
            previous=await conn.fetchrow('SELECT payload,payload_sha256,max_attempts FROM jvm_jobs_proto WHERE id=$1',identity)
            if previous['payload_sha256']!=sha or links.checksum(json.loads(previous['payload']))[1]!=sha or previous['max_attempts']!=max_attempts:
                raise ValueError('Job identity has different/corrupt inputs')
    return bool(inserted)


async def claim(conn,worker,lease_seconds=180):
    if not isinstance(worker,str) or not 1<=len(worker)<=128 or type(lease_seconds) is not int or not 1<=lease_seconds<=600:
        raise ValueError('Invalid worker lease')
    async with conn.transaction():
        exhausted=await conn.fetch('''SELECT id,attempts FROM jvm_jobs_proto WHERE state='processing'
            AND lease_until<=clock_timestamp() AND attempts>=max_attempts ORDER BY lease_until LIMIT 100 FOR UPDATE SKIP LOCKED''')
        for row in exhausted:
            await conn.execute("UPDATE jvm_jobs_proto SET state='dead',token=NULL,lease_until=NULL,error='lease_attempts_exhausted' WHERE id=$1",row['id'])
            await conn.execute("INSERT INTO jvm_job_states_proto(job_id,state,attempt) VALUES($1,'dead',$2)",row['id'],row['attempts'])
        for _ in range(32):
            row=await conn.fetchrow('''SELECT * FROM jvm_jobs_proto WHERE attempts<max_attempts AND
                ((state='stored' AND available_at<=clock_timestamp()) OR (state='processing' AND lease_until<=clock_timestamp()))
                ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED''')
            if row is None:return None
            try:
                parsed=json.loads(row['payload'])
                identity,_,sha=validate_job(parsed)
                if sha!=row['payload_sha256'] or identity!=row['id']:raise ValueError('Payload identity/checksum mismatch')
            except (ValueError,TypeError,KeyError,AttributeError):
                await conn.execute("UPDATE jvm_jobs_proto SET state='dead',token=NULL,lease_until=NULL,worker=$2,error='poison_job_validation_failed' WHERE id=$1",row['id'],worker)
                await conn.execute("INSERT INTO jvm_job_states_proto(job_id,state,attempt) VALUES($1,'dead',$2)",row['id'],row['attempts'])
                continue
            break
        else:return None
        token=uuid.uuid4()
        await conn.execute("UPDATE jvm_jobs_proto SET state='processing',attempts=attempts+1,token=$2,worker=$3,lease_until=clock_timestamp()+make_interval(secs=>$4),error=NULL WHERE id=$1",row['id'],token,worker,lease_seconds)
        await conn.execute("INSERT INTO jvm_job_states_proto(job_id,state,attempt) VALUES($1,'processing',$2)",row['id'],row['attempts']+1)
    return {'id':row['id'],'token':token,'attempt':row['attempts']+1,'job':parsed}


async def complete(conn,identity,token):
    if not conn.is_in_transaction():raise RuntimeError('Completion requires the evidence transaction')
    row=await conn.fetchrow("UPDATE jvm_jobs_proto SET state='done',lease_until=NULL,error=NULL WHERE id=$1 AND token=$2 AND state='processing' AND lease_until>clock_timestamp() RETURNING attempts",uuid.UUID(str(identity)),uuid.UUID(str(token)))
    if row is None:raise StaleLease('Expired/replaced JVM job lease')
    await conn.execute("INSERT INTO jvm_job_states_proto(job_id,state,attempt) VALUES($1,'done',$2)",uuid.UUID(str(identity)),row['attempts'])


async def renew(conn,identity,token,lease_seconds=180):
    if type(lease_seconds) is not int or not 1<=lease_seconds<=600:raise ValueError('Invalid lease')
    result=await conn.execute("UPDATE jvm_jobs_proto SET lease_until=GREATEST(lease_until,clock_timestamp()+make_interval(secs=>$3)) WHERE id=$1 AND token=$2 AND state='processing' AND lease_until>clock_timestamp()",uuid.UUID(str(identity)),uuid.UUID(str(token)),lease_seconds)
    return result=='UPDATE 1'


async def fail(conn,identity,token,error,backoff_seconds=30):
    if type(backoff_seconds) is not int or not 0<=backoff_seconds<=3600:raise ValueError('Invalid retry delay')
    async with conn.transaction():
        row=await conn.fetchrow("""UPDATE jvm_jobs_proto SET state=CASE WHEN attempts>=max_attempts THEN 'dead' ELSE 'stored' END,
            token=NULL,lease_until=NULL,error=$3,available_at=clock_timestamp()+make_interval(secs=>$4)
            WHERE id=$1 AND token=$2 AND state='processing' AND lease_until>clock_timestamp() RETURNING state,attempts""",uuid.UUID(str(identity)),uuid.UUID(str(token)),str(error)[:1000],backoff_seconds)
        if row is None:return False
        await conn.execute('INSERT INTO jvm_job_states_proto(job_id,state,attempt) VALUES($1,$2,$3)',uuid.UUID(str(identity)),row['state'],row['attempts'])
    return True
