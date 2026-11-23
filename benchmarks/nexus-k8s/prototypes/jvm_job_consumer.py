"""Gated experimental FULL-WAL consumer; ack only after committed request evidence.

Trusted ingress envelopes must originate from an internal producer, not a public API.
No lease/backoff/dead-letter scheduler is implemented here.
"""
import jvm_request_workflow as workflow


async def one(journal, pool, session, enabled=False, before_commit=None, after_commit=None):
    if not enabled:
        return {'state':'disabled'}
    pending=journal.peek(1)
    if not pending:
        return {'state':'empty'}
    identity,_,job=pending[0]
    if job.get('version')!=1 or job.get('kind')!='jvm' or not isinstance(job.get('trusted_ingress'),dict):
        raise ValueError('Unsupported internal JVM job envelope')
    result=await workflow.run(pool,session,job['request_id'],job['origin'],job['path'],job['digest'],job['source'],
                              link_ingress=True,trusted_ingress=job['trusted_ingress'],before_commit=before_commit)
    if after_commit is not None:
        await after_commit()
    journal.ack([identity])
    return {'state':'done','result':result}
