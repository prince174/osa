"""Own test containers only: separate offline WAL writer and post-restart drainer."""
import asyncio
import json
from pathlib import Path
import sys
sys.path[:0]=['/test/prototypes','/app']


async def main():
    import durable_spool
    if sys.argv[1]=='--put':
        journal=durable_spool.Journal('jvm-jobs','outage',path='/spool/jobs.sqlite3')
        try:
            assert journal.conn.execute('PRAGMA synchronous').fetchone()[0]==2
            journal.put_many([json.loads(Path('/evidence/envelope.json').read_text())])
            print(json.dumps({'pending':journal.count(),'synchronous':'FULL','writer_without_network':True}))
        finally:journal.close()
        return
    import asyncpg
    import jvm_lease_consumer as consumer
    pool=await asyncpg.create_pool('postgresql://postgres@127.0.0.1/postgres',min_size=1,max_size=2)
    try:
        if sys.argv[1]=='--dump':
            print(await pool.fetchval('SELECT payload FROM jvm_jobs_proto ORDER BY created_at LIMIT 1'));return
        journal=durable_spool.Journal('jvm-jobs','outage',path='/spool/jobs.sqlite3')
        try:
            before=journal.count()
            while journal.count():await consumer.accept(journal,pool,enabled=True)
            print(json.dumps({'before':before,'pending':journal.count(),'jobs':await pool.fetchval('SELECT count(*) FROM jvm_jobs_proto')}))
        finally:journal.close()
    finally:await pool.close()


asyncio.run(main())
