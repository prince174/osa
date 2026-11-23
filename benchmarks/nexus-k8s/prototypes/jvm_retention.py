"""Experimental bounded retention; never connected to production scheduler/settings."""
SCHEMA = """CREATE INDEX IF NOT EXISTS jvm_eval_proto_created ON jvm_feed_evaluations_proto(created_at,id);
CREATE INDEX IF NOT EXISTS jvm_eval_proto_inventory ON jvm_feed_evaluations_proto(digest,parser_revision);
CREATE INDEX IF NOT EXISTS jvm_inventory_proto_created ON jvm_inventory_results_proto(created_at);"""


async def cleanup(conn, snapshot_days=90, inventory_days=30, batch=1000, enabled=True, manual=False):
    if (type(snapshot_days) is not int or not 1<=snapshot_days<=3650 or
            type(inventory_days) is not int or not 1<=inventory_days<=3650 or
            type(batch) is not int or not 1<=batch<=1000 or type(enabled) is not bool or type(manual) is not bool):
        raise ValueError('Invalid retention configuration')
    empty={'snapshots':0,'inventories':0,'protected_snapshots':0,'protected_inventories':0}
    if not enabled and not manual:
        return {'state':'disabled',**empty}
    async with conn.transaction():
        acquired=await conn.fetchval("SELECT pg_try_advisory_xact_lock(hashtextextended('osa:jvm-retention-proto',0))")
        if not acquired:
            return {'state':'busy',**empty}
        expired=await conn.fetch('SELECT id FROM jvm_feed_evaluations_proto WHERE created_at<now()-make_interval(days=>$1) ORDER BY created_at,id LIMIT $2 FOR UPDATE SKIP LOCKED',snapshot_days,batch)
        ids=[];protected_snapshots=0
        for row in expired:
            free=await conn.fetchval('SELECT pg_try_advisory_xact_lock(hashtextextended($1,0))','osa:jvm-evaluation-proto:'+str(row['id']))
            if free:
                ids.append(row['id'])
            else:
                protected_snapshots+=1
        await conn.execute('DELETE FROM jvm_feed_evaluations_proto WHERE id=ANY($1::uuid[])',ids)
        candidates=await conn.fetch('''SELECT i.digest,i.parser_revision FROM jvm_inventory_results_proto i
            WHERE i.created_at<now()-make_interval(days=>$1)
            AND NOT EXISTS(SELECT 1 FROM jvm_feed_evaluations_proto e WHERE e.digest=i.digest AND e.parser_revision=i.parser_revision)
            ORDER BY i.created_at,i.digest,i.parser_revision LIMIT $2 FOR UPDATE OF i SKIP LOCKED''',inventory_days,batch)
        deleted=protected_inventories=0
        for row in candidates:
            key='osa:jvm-inventory-proto:'+row['digest']+':'+row['parser_revision']
            if not await conn.fetchval('SELECT pg_try_advisory_xact_lock(hashtextextended($1,0))',key):
                protected_inventories+=1;continue
            status=await conn.execute('''DELETE FROM jvm_inventory_results_proto i WHERE digest=$1 AND parser_revision=$2
                AND NOT EXISTS(SELECT 1 FROM jvm_feed_evaluations_proto e WHERE e.digest=i.digest AND e.parser_revision=i.parser_revision)''',row['digest'],row['parser_revision'])
            deleted+=int(status.split()[-1])
        return {'state':'complete','snapshots':len(ids),'inventories':deleted,
                'protected_snapshots':protected_snapshots,'protected_inventories':protected_inventories}
