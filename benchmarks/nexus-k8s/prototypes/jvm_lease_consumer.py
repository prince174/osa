"""Experimental WAL -> committed stored job -> leased workflow with atomic completion."""
import jvm_job_queue as queue
import jvm_request_workflow as workflow
import json
import asyncio
import hashlib
import asyncpg
import jvm_wal_quarantine as quarantine


async def accept(journal,pool,enabled=False,after_commit=None,quarantine_invalid=False,record_quarantine_ack=False,after_ack=None):
    if not enabled:return {'state':'disabled'}
    # Read raw bytes/text first: malformed JSON must remain preservable, rather
    # than failing inside Journal.peek before an intake decision is possible.
    with journal.lock:
        row=journal.conn.execute('SELECT id,created,payload FROM outbox ORDER BY rowid LIMIT 1').fetchone()
    if row is None:return {'state':'empty'}
    identity,created,raw=row;reason=None
    try:job=json.loads(raw)
    except (ValueError,UnicodeError):
        if not quarantine_invalid:raise
        reason='invalid_job_json'
    async with pool.acquire() as conn:
        if conn.is_in_transaction():raise RuntimeError('WAL ack requires independently committed enqueue')
        if reason is None:
            try:inserted=await queue.enqueue(conn,job)
            except (ValueError,TypeError,KeyError,AttributeError):
                if not quarantine_invalid:raise
                reason='invalid_job_or_identity'
        if reason is not None:
            inserted=await quarantine.save(conn,identity,created,raw,reason)
    if after_commit is not None:await after_commit()
    journal.ack([identity])
    if after_ack is not None:await after_ack()
    result={'state':'quarantined' if reason is not None else 'stored','inserted':inserted}
    if reason is not None and record_quarantine_ack:
        payload=raw.encode('utf-8') if isinstance(raw,str) else bytes(raw)
        try:
            async with asyncio.timeout(5),pool.acquire() as conn:
                await quarantine.record_ack(conn,identity,hashlib.sha256(payload).hexdigest())
            result['ack_recorded']=True
        except (OSError,TimeoutError,asyncpg.PostgresError,asyncpg.InterfaceError):
            # Evidence is durable already. An unknown ACK pins it for retention;
            # never infer acknowledgement from elapsed time or a failed DB write.
            result['ack_recorded']=False
    return result


async def execute(pool,session,claimed,before_commit=None):
    job=claimed['job']
    async def finish(connection):await queue.complete(connection,claimed['id'],claimed['token'])
    return await workflow.run(pool,session,job['request_id'],job['origin'],job['path'],job['digest'],job['source'],
        link_ingress=True,trusted_ingress=job['trusted_ingress'],completion=finish,before_commit=before_commit)
