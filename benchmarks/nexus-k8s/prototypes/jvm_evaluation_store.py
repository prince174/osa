"""Experimental immutable feed snapshots pinned to immutable inventory evidence."""
import hashlib
import json
import uuid
from urllib.parse import urlsplit
import jvm_inventory_store as inventories

SCHEMA = """CREATE TABLE IF NOT EXISTS jvm_feed_evaluations_proto (
 id uuid PRIMARY KEY,
 digest text NOT NULL,
 parser_revision text NOT NULL,
 inventory_sha256 text NOT NULL,
 feed_source text NOT NULL,
 payload_sha256 text NOT NULL,
 evaluation jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(digest,parser_revision) REFERENCES jvm_inventory_results_proto(digest,parser_revision)
)"""


def checksum(value):
    canonical=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    return canonical,hashlib.sha256(canonical.encode()).hexdigest()


def evidence_checksum(digest,revision,inventory_sha256,source,evaluation):
    return checksum({'digest':digest,'parser_revision':revision,'inventory_sha256':inventory_sha256,
                     'feed_source':source,'evaluation':evaluation})[1]


def validate(evaluation, inventory):
    config=evaluation.get('feed_config')
    if (evaluation.get('status') not in ('partial','evaluated') or
            evaluation.get('dependency_completeness')!='unknown' or not isinstance(config,dict) or
            set(config)!= {'openssf','osv_vuln'} or any(type(value) is not bool for value in config.values())):
        raise ValueError('Expected explicit feed config and coverage')
    packages=evaluation.get('packages')
    expected={component['purl'] for component in inventory['components']}
    if not isinstance(packages,list) or {p['purl'] for p in packages}!=expected or len(packages)!=len(expected):
        raise ValueError('Evaluation PURLs differ from inventory')
    for package in packages:
        expected_paths={c['archive_path'] for c in inventory['components'] if c['purl']==package['purl']}
        if set(package.get('paths',[]))!=expected_paths:
            raise ValueError('Evaluation paths differ from inventory')
        if package['state'] not in ('evaluated','error','disabled') or not isinstance(package['findings'],list):
            raise ValueError('Invalid package outcome')
        if package['state']!='evaluated' and package['findings']:
            raise ValueError('Failed/disabled packages cannot carry clean evaluation findings')
    if (evaluation.get('evaluated_purls')!=sum(p['state']=='evaluated' for p in packages) or
            evaluation.get('error_purls')!=sum(p['state']=='error' for p in packages) or
            evaluation.get('finding_count')!=sum(len(p['findings']) for p in packages) or
            evaluation.get('unknown_archives')!=inventory['archives_without_coordinates']):
        raise ValueError('Inconsistent evaluation coverage counters')
    if evaluation['status']=='evaluated' and (inventory['status']=='partial' or
            inventory['archives_without_coordinates'] or any(p['state']!='evaluated' for p in packages)):
        raise ValueError('Incomplete evaluation cannot be marked evaluated')


async def save(conn, request_id, digest, revision, expected_inventory_sha256, source, evaluation, before_commit=None):
    request_id=uuid.UUID(str(request_id))
    target=urlsplit(source)
    if target.scheme not in ('http','https') or not target.hostname or target.username or target.password or target.fragment or target.query:
        raise ValueError('Invalid feed source')
    async with conn.transaction():
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-evaluation-proto:'+str(request_id))
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-inventory-proto:'+digest+':'+revision)
        inventory=await inventories.load(conn,digest,revision)
        if inventory is None:
            raise ValueError('Inventory missing')
        _,actual=inventories.validate(digest,revision,inventory)
        if actual!=expected_inventory_sha256:
            raise ValueError('Inventory fingerprint mismatch')
        validate(evaluation,inventory)
        payload,_=checksum(evaluation)
        sha=evidence_checksum(digest,revision,actual,source,evaluation)
        previous=await conn.fetchrow('SELECT * FROM jvm_feed_evaluations_proto WHERE id=$1',request_id)
        if previous:
            stored=evidence_checksum(previous['digest'],previous['parser_revision'],previous['inventory_sha256'],previous['feed_source'],json.loads(previous['evaluation']))
            if stored!=previous['payload_sha256']:
                raise ValueError('Stored evaluation corrupted')
            if (previous['digest'],previous['parser_revision'],previous['inventory_sha256'],previous['feed_source'],stored)!=(digest,revision,actual,source,sha):
                raise ValueError('Request identity already has different evidence')
            return {'inserted':False,'id':str(request_id)}
        await conn.execute('INSERT INTO jvm_feed_evaluations_proto(id,digest,parser_revision,inventory_sha256,feed_source,payload_sha256,evaluation) VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)',
                           request_id,digest,revision,actual,source,sha,payload)
        if before_commit is not None:
            await before_commit()
    return {'inserted':True,'id':str(request_id)}


async def load(conn, request_id):
    row=await conn.fetchrow('''SELECT e.*,i.inventory AS inventory_payload,i.payload_sha256 AS inventory_checksum
        FROM jvm_feed_evaluations_proto e LEFT JOIN jvm_inventory_results_proto i
        ON i.digest=e.digest AND i.parser_revision=e.parser_revision WHERE e.id=$1''',uuid.UUID(str(request_id)))
    if row is None:
        return None
    inventory=json.loads(row['inventory_payload']) if row['inventory_payload'] is not None else None
    if inventory is None or inventories.validate(row['digest'],row['parser_revision'],inventory)[1]!=row['inventory_checksum'] or row['inventory_checksum']!=row['inventory_sha256']:
        raise ValueError('Inventory evidence mismatch')
    evaluation=json.loads(row['evaluation'])
    if evidence_checksum(row['digest'],row['parser_revision'],row['inventory_sha256'],row['feed_source'],evaluation)!=row['payload_sha256']:
        raise ValueError('Stored evaluation corrupted')
    validate(evaluation,inventory)
    return {'id':str(row['id']),'digest':row['digest'],'parser_revision':row['parser_revision'],
            'inventory_sha256':row['inventory_sha256'],'feed_source':row['feed_source'],
            'created_at':row['created_at'].isoformat(),'evaluation':evaluation}
