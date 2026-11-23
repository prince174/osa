"""No network: own PostgreSQL snapshots of prior real WAR + OSV evidence."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,'/test/prototypes')


async def main():
    import asyncpg
    import jvm_inventory_store as inventories
    import jvm_evaluation_store as snapshots
    for _ in range(60):
        try:
            first=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
            break
        except (OSError,asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    other=await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres')
    try:
        await first.execute(inventories.SCHEMA);await first.execute(snapshots.SCHEMA)
        fixture=json.loads(Path('/test/ingress-runs/jvm-process-20261121-a/result.json').read_text())
        evaluation=json.loads(Path('/test/ingress-runs/jvm-feeds-20261121-b/result.json').read_text())['real_evaluation']
        digest=fixture['real_war_digest'];revision='snapshot-fixture-v1';inventory=fixture['real_inventory']
        stored=await inventories.save(first,digest,revision,inventory);sha=stored['payload_sha256']
        identity=uuid.uuid4();source='https://api.osv.dev/v1/query'
        args=(identity,digest,revision,sha,source,evaluation)
        async def fail():
            raise RuntimeError('Expected precommit rollback')
        try:
            await snapshots.save(first,*args,before_commit=fail)
        except RuntimeError:
            pass
        else:
            raise AssertionError('Rollback hook ignored')
        assert await snapshots.load(other,identity) is None
        answers=await asyncio.gather(snapshots.save(first,*args),snapshots.save(other,*args))
        assert sorted(answer['inserted'] for answer in answers)==[False,True]
        saved=await snapshots.load(other,identity);assert saved['evaluation']==evaluation
        assert not (await snapshots.save(first,*args))['inserted']
        assert (await snapshots.load(first,identity))['created_at']==saved['created_at']
        changed=copy.deepcopy(evaluation)
        changed['feed_config']['osv_vuln']=False
        for package in changed['packages']:
            package['findings']=[f for f in package['findings'] if f['type']=='malware']
        changed['finding_count']=sum(len(p['findings']) for p in changed['packages'])
        try:
            await snapshots.save(first,identity,digest,revision,sha,source,changed)
        except ValueError:
            pass
        else:
            raise AssertionError('Historical snapshot overwritten')
        second_id=uuid.uuid4();await snapshots.save(first,second_id,digest,revision,sha,source,changed)
        assert (await snapshots.load(other,identity))==saved
        assert (await snapshots.load(other,second_id))['evaluation']['finding_count']==0
        for wrong_sha,wrong_eval in [('0'*64,evaluation),(sha,{**evaluation,'status':'evaluated'})]:
            try:
                await snapshots.save(first,uuid.uuid4(),digest,revision,wrong_sha,source,wrong_eval)
            except ValueError:
                pass
            else:
                raise AssertionError('Mismatched/incomplete evidence accepted')
        try:
            await first.execute('DELETE FROM jvm_inventory_results_proto WHERE digest=$1',digest)
        except asyncpg.ForeignKeyViolationError:
            pass
        else:
            raise AssertionError('Referenced inventory removed')
        await first.execute("UPDATE jvm_feed_evaluations_proto SET evaluation=jsonb_set(evaluation,'{finding_count}','999') WHERE id=$1",second_id)
        for operation in (snapshots.load(first,second_id),snapshots.save(other,second_id,digest,revision,sha,source,changed)):
            try:
                await operation
            except ValueError:
                pass
            else:
                raise AssertionError('Corrupted snapshot accepted')
        assert await snapshots.load(first,identity)==saved
        metadata_id=uuid.uuid4();await snapshots.save(first,metadata_id,digest,revision,sha,source,changed)
        await first.execute("UPDATE jvm_feed_evaluations_proto SET feed_source='https://example.invalid/query' WHERE id=$1",metadata_id)
        try:
            await snapshots.load(first,metadata_id)
        except ValueError:
            pass
        else:
            raise AssertionError('Corrupted provenance accepted')
        assert await first.fetchval('SELECT count(*) FROM jvm_feed_evaluations_proto')==3
        print(json.dumps({'pass':True,'prior_real_findings':evaluation['finding_count'],'confirmed_purls':evaluation['evaluated_purls'],
              'unknown_archives':len(evaluation['unknown_archives']),'rollback':True,'parallel_insert_once':True,
              'replay_preserves_timestamp':True,'new_evaluation_separate':True,'history_unchanged':True,
              'fingerprint_and_partial_guard':True,'referenced_inventory_delete_refused':True,'tamper_detected':True,'provenance_tamper_detected':True,
              'scope':'Disposable PG only; prior OSV evidence, zero network/downloads or live service events/GUI'}))
    finally:
        await first.close();await other.close()


asyncio.run(main())
