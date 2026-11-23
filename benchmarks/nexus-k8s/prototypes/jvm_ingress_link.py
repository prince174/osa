"""Experimental durable link from snapshot UUID to a captured Nginx receipt UUID."""
import hashlib
import json
import uuid
from urllib.parse import urlsplit

SCHEMA="""CREATE TABLE IF NOT EXISTS jvm_ingress_links_proto (
 request_id uuid PRIMARY KEY REFERENCES jvm_feed_evaluations_proto(id) ON DELETE CASCADE,
 ingress_id uuid NOT NULL UNIQUE,
 evidence jsonb NOT NULL,
 evidence_sha256 text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
)"""


def checksum(evidence):
    payload=json.dumps(evidence,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    return payload,hashlib.sha256(payload.encode()).hexdigest()


def prepare(request_id, digest, origin, path, receipt):
    request_id=uuid.UUID(str(request_id));ingress_id=uuid.UUID(str(receipt['request_id']))
    if receipt['http_status']!=200 or receipt['registration_status']!='204':
        raise ValueError('Unconfirmed ingress receipt')
    target=urlsplit(origin)
    if target.scheme not in ('http','https') or not target.hostname or target.username or target.password or target.query or target.fragment or target.path not in ('','/'):
        raise ValueError('Invalid ingress origin')
    if not path.startswith('/') or '?' in path or '#' in path or len(path)>4096:
        raise ValueError('Invalid artifact path')
    evidence={'snapshot_id':str(request_id),'ingress_id':str(ingress_id),'digest':digest,
              'origin':origin,'path':path,'http_status':200,'registration_status':'204'}
    return evidence


async def save(conn, request_id, digest, origin, path, receipt):
    evidence=prepare(request_id,digest,origin,path,receipt)
    request_id=uuid.UUID(evidence['snapshot_id']);ingress_id=uuid.UUID(evidence['ingress_id'])
    payload,sha=checksum(evidence)
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-evaluation-proto:'+str(request_id))
        actual=await conn.fetchval('SELECT digest FROM jvm_feed_evaluations_proto WHERE id=$1',request_id)
        if actual!=digest:
            raise ValueError('Missing or mismatched snapshot')
        previous=await load(conn,request_id)
        if previous is not None:
            if checksum(previous)[1]!=sha:
                raise ValueError('Snapshot has different ingress evidence')
            return False
        status=await conn.execute('INSERT INTO jvm_ingress_links_proto(request_id,ingress_id,evidence,evidence_sha256) VALUES($1,$2,$3::jsonb,$4) ON CONFLICT DO NOTHING',request_id,ingress_id,payload,sha)
        if status!='INSERT 0 1':
            raise ValueError('Ingress receipt already linked to another snapshot')
    return True


async def load(conn, request_id):
    row=await conn.fetchrow('''SELECT l.*,s.digest FROM jvm_ingress_links_proto l
        JOIN jvm_feed_evaluations_proto s ON s.id=l.request_id WHERE l.request_id=$1''',uuid.UUID(str(request_id)))
    if row is None:return None
    evidence=json.loads(row['evidence'])
    if (checksum(evidence)[1]!=row['evidence_sha256'] or evidence.get('snapshot_id')!=str(row['request_id']) or
            evidence.get('ingress_id')!=str(row['ingress_id']) or evidence.get('digest')!=row['digest']):
        raise ValueError('Ingress evidence integrity error')
    return evidence
