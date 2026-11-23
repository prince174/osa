"""Own disposable PostgreSQL: real prior WAR inventory, replay/concurrency/rollback."""
import asyncio
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import uuid


async def inside():
    import asyncpg
    sys.path.insert(0, '/test/prototypes')
    import jvm_inventory_store as store
    for _ in range(60):
        try:
            first = await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres', command_timeout=10)
            break
        except (OSError, asyncpg.CannotConnectNowError):
            await asyncio.sleep(.25)
    else:
        raise RuntimeError('Own PostgreSQL unavailable')
    other = await asyncpg.connect('postgresql://postgres@127.0.0.1/postgres', command_timeout=10)
    fixture = json.loads(Path('/test/ingress-runs/jvm-corruption-20261121-a/inventory.json').read_text())
    digest, result = 'sha256:'+fixture['sha256'], fixture['result']
    revision = 'literal-properties-v1'
    try:
        await first.execute(store.SCHEMA)
        async def fail():
            raise RuntimeError('Expected failure before commit')
        try:
            await store.save(first, digest, revision, result, fail)
        except RuntimeError:
            pass
        else:
            raise AssertionError('Rollback hook was not called')
        assert await store.load(other, digest, revision) is None
        saved = await asyncio.gather(store.save(first, digest, revision, result), store.save(other, digest, revision, result))
        assert sorted(row['inserted'] for row in saved) == [False, True]
        assert await store.load(other, digest, revision) == result
        assert not (await store.save(first, digest, revision, result))['inserted']
        changed = copy.deepcopy(result)
        changed['components'] = changed['components'][:-1]
        try:
            await store.save(first, digest, revision, changed)
        except ValueError:
            pass
        else:
            raise AssertionError('Immutable result overwritten')
        assert await store.load(first, digest, revision) == result
        assert await store.load(first, 'sha256:'+'f'*64, revision) is None
        assert await store.load(first, digest, 'literal-properties-v2') is None
        # Parser upgrades get a separate key; current results are never overwritten.
        assert (await store.save(first, digest, 'literal-properties-v2', result))['inserted']
        partial = copy.deepcopy(result)
        partial['status'] = 'partial'
        partial['issues'] = [{'path':'fixture.jar','reason':'test_partial'}]
        assert (await store.save(first, digest, 'partial-fixture-v1', partial))['inserted']
        assert (await store.load(first, digest, 'partial-fixture-v1'))['status']=='partial'
        for invalid_digest in ('latest', 'sha256:'+'F'*64, 'sha256:short'):
            try:
                await store.save(first, invalid_digest, revision, result)
            except ValueError:
                pass
            else:
                raise AssertionError('Invalid digest accepted')
        await first.execute("UPDATE jvm_inventory_results_proto SET inventory=jsonb_set(inventory,'{components}','[]') WHERE parser_revision='literal-properties-v2'")
        try:
            await store.load(first, digest, 'literal-properties-v2')
        except ValueError:
            pass
        else:
            raise AssertionError('Tampered payload accepted')
        try:
            await store.save(first, digest, 'literal-properties-v2', result)
        except ValueError:
            pass
        else:
            raise AssertionError('Tampered cache accepted as successful replay')
        assert await store.load(first, digest, revision)==result
        assert await first.fetchval('SELECT count(*) FROM jvm_inventory_results_proto')==3
        print(json.dumps({'pass':True,'digest':digest,'confirmed_purls':len({r['purl'] for r in result['components']}),
            'unknown_archives':len(result['archives_without_coordinates']), 'single_key_rows':1,
            'rollback':True,'parallel_insert_once':True,'replay':True,'immutable':True,'parser_revision_isolated':True,
            'partial_preserved':True,'invalid_digests_refused':True,'tamper_detected':True,
            'scope':'Disposable PG only; no real application events, feeds or GUI'}))
    finally:
        await first.close()
        await other.close()


def host():
    base = Path(__file__).resolve().parent
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True)
    parser.add_argument('--pipeline',action='store_true')
    parser.add_argument('--feeds',action='store_true')
    parser.add_argument('--snapshots',action='store_true')
    parser.add_argument('--workflow',action='store_true')
    parser.add_argument('--retention',action='store_true')
    parser.add_argument('--api',action='store_true')
    parser.add_argument('--links',action='store_true')
    parser.add_argument('--wal',action='store_true')
    parser.add_argument('--leases',action='store_true')
    parser.add_argument('--poison',action='store_true')
    parser.add_argument('--wal-quarantine',action='store_true')
    parser.add_argument('--quarantine-ack',action='store_true')
    parser.add_argument('--quarantine-review',action='store_true')
    parser.add_argument('--quarantine-purge',action='store_true')
    args=parser.parse_args()
    import re
    if not re.fullmatch(r'[A-Za-z0-9-]{1,44}',args.run):parser.error('Invalid run')
    directory = base/'ingress-runs'/args.run
    directory.mkdir(exist_ok=False)
    name = 'osa-jvm-store-'+uuid.uuid4().hex[:10]
    label = 'jvm-store-20261121'
    def docker(*args, **kwargs):
        return subprocess.run(['docker',*args],capture_output=True,text=True,check=True,**kwargs)
    try:
        docker('run','-d','--rm','--name',name,'--label','osa.test='+label,'--cpus','2','--memory','384m',
               '-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:17-alpine')
        entry = '/test/jvm-quarantine-purge-check.py' if args.quarantine_purge else '/test/jvm-quarantine-review-check.py' if args.quarantine_review else '/test/jvm-quarantine-ack-check.py' if args.quarantine_ack else '/test/jvm-wal-quarantine-check.py' if args.wal_quarantine else '/test/jvm-poison-check.py' if args.poison else '/test/jvm-lease-check.py' if args.leases else '/test/jvm-wal-check.py' if args.wal else '/test/jvm-link-check.py' if args.links else '/test/jvm-api-check.py' if args.api else '/test/jvm-retention-check.py' if args.retention else '/test/jvm-workflow-check.py' if args.workflow else '/test/jvm-snapshots-check.py' if args.snapshots else '/test/jvm-feeds-check.py' if args.feeds else '/test/jvm-pipeline-check.py' if args.pipeline else '/test/jvm-store-check.py'
        check = docker('run','--rm','--network','container:'+name,'--cpus','1','--memory','512m' if args.pipeline or args.workflow else '256m',
            '-v',str(base)+':/test:ro','--entrypoint','python','osa-proxy:ingress-digest-v32',entry,'--inside',timeout=240 if args.workflow else 180 if args.feeds else 120)
        proof=json.loads(check.stdout)
        (directory/'result.json').write_text(json.dumps(proof,indent=2)+'\n')
        print(json.dumps({k:v for k,v in proof.items() if k not in ('real_inventory','real_evaluation','synthetic_controls','report')}))
    except subprocess.CalledProcessError as error:
        (directory/'failure.txt').write_text((error.stdout or '')+(error.stderr or ''))
        raise
    finally:
        inspected = docker('inspect',name)
        metadata=json.loads(inspected.stdout)[0]
        assert metadata['Config']['Labels'].get('osa.test')==label
        docker('stop',name)
        (directory/'cleanup.json').write_text(json.dumps({'own_container':name,'removed':True})+'\n')


if __name__=='__main__':
    asyncio.run(inside()) if '--inside' in sys.argv else host()
