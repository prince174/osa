"""Experimental atomic observation request; historical UUID replay is not a fresh check."""
import asyncio
import uuid
from jvm_archive_inventory import Limits
import jvm_inventory_pipeline as pipeline
import jvm_inventory_store as inventories
import jvm_inventory_feeds as feeds
import jvm_evaluation_store as snapshots
import jvm_ingress_link as ingress_links


async def run(pool, session, request_id, origin, path, digest, source,
              openssf=True, vulnerabilities=True, limits=Limits(), before_commit=None, link_ingress=False, trusted_ingress=None, completion=None):
    request_id=uuid.UUID(str(request_id))
    revision=pipeline.parser_revision(limits)
    inventories.validate_key(digest,revision)
    config={'openssf':openssf,'osv_vuln':vulnerabilities}
    if any(type(value) is not bool for value in config.values()):
        raise ValueError('Feed flags must be boolean')
    ingress=None
    if trusted_ingress is not None:
        if not link_ingress:
            raise ValueError('Trusted ingress requires linkage enabled')
        ingress=ingress_links.prepare(request_id,digest,trusted_ingress['origin'],trusted_ingress['path'],trusted_ingress['receipt'])
    async with asyncio.timeout(180), pool.acquire() as connection, connection.transaction():
        await connection.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))',
                                 'osa:jvm-evaluation-proto:'+str(request_id))
        previous=await snapshots.load(connection,request_id)
        if previous is not None:
            if (previous['digest'],previous['parser_revision'],previous['feed_source'],previous['evaluation']['feed_config'])!=(digest,revision,source,config):
                raise ValueError('Request identity already has different inputs')
            linked=await ingress_links.load(connection,request_id) if link_ingress else None
            if ingress is not None and ingress!=linked:
                raise ValueError('Historical request has different or missing ingress evidence')
            if completion is not None:await completion(connection)
            return {'historical_replay':True,'snapshot':previous,'download_registration':linked}
        artifact=await pipeline.analyze(connection,session,origin,path,digest,limits)
        inventory=artifact['inventory']
        # A single owned connection avoids pool starvation when every workflow
        # holds its transaction. Per-PURL cache checks are sequential in this mode.
        evaluation=await feeds.evaluate(None,session,inventory,source,openssf,vulnerabilities,connection=connection)
        _,sha=inventories.validate(digest,revision,inventory)
        await snapshots.save(connection,request_id,digest,revision,sha,source,evaluation)
        linked=None
        if link_ingress:
            receipt=({'request_id':ingress['ingress_id'],'http_status':200,'registration_status':'204'}
                     if ingress is not None else artifact.get('download_receipt'))
            if receipt is not None and (receipt['request_id'] is not None or receipt['registration_status'] is not None):
                receipt_origin=ingress['origin'] if ingress is not None else origin
                receipt_path=ingress['path'] if ingress is not None else path
                await ingress_links.save(connection,request_id,digest,receipt_origin,receipt_path,receipt)
                linked=await ingress_links.load(connection,request_id)
        if before_commit is not None:
            await before_commit()
        if completion is not None:await completion(connection)
        saved=await snapshots.load(connection,request_id)
    return {'historical_replay':False,'inventory_reused':artifact['reused'],
            'download_receipt':artifact.get('download_receipt'),'download_registration':linked,'snapshot':saved}
