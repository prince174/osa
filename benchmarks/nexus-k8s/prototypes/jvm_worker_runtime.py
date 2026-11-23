"""Experimental one-claim runtime with renewal, fenced cancellation and retry.

Not registered as a live OSA worker role. Caller supplies a pool of at least two slots.
"""
import asyncio
import math
import asyncpg
import jvm_job_queue as queue
import jvm_lease_consumer as consumer


async def once(pool,session,worker,enabled=False,lease_seconds=180,renew_interval=30,backoff_seconds=30,before_commit=None):
    if not enabled:return {'state':'disabled'}
    if (type(lease_seconds) is not int or not 1<=lease_seconds<=600 or
            type(renew_interval) not in (int,float) or not math.isfinite(renew_interval) or
            not 0<renew_interval<lease_seconds/2 or type(backoff_seconds) is not int or not 0<=backoff_seconds<=3600):
        raise ValueError('Invalid worker lease/renewal/retry configuration')
    if pool.get_max_size()<2:raise ValueError('Worker requires separate execution and renewal connections')
    try:
        async with asyncio.timeout(5),pool.acquire() as conn:claimed=await queue.claim(conn,worker,lease_seconds)
    except (OSError,TimeoutError,asyncpg.PostgresConnectionError,asyncpg.InterfaceError) as error:
        return {'state':'deferred','error':type(error).__name__}
    if claimed is None:return {'state':'idle'}
    task=asyncio.create_task(consumer.execute(pool,session,claimed,before_commit=before_commit))
    renewals=0
    try:
        while True:
            done,_=await asyncio.wait({task},timeout=renew_interval)
            if done:
                result=await task
                return {'state':'done','attempt':claimed['attempt'],'renewals':renewals,'result':result}
            async with asyncio.timeout(renew_interval), pool.acquire() as conn:
                renewed=await queue.renew(conn,claimed['id'],claimed['token'],lease_seconds)
            if not renewed:
                if task.done():
                    result=await task
                    return {'state':'done','attempt':claimed['attempt'],'renewals':renewals,'result':result}
                raise queue.StaleLease('Lease lost during execution')
            renewals+=1
    except asyncio.CancelledError:
        raise
    except Exception as error:
        task.cancel();await asyncio.gather(task,return_exceptions=True)
        try:
            async with asyncio.timeout(5),pool.acquire() as conn:
                retried=await queue.fail(conn,claimed['id'],claimed['token'],type(error).__name__,backoff_seconds)
            return {'state':'retry' if retried else 'lease_lost','error':type(error).__name__}
        except Exception:
            return {'state':'deferred','error':type(error).__name__}
    finally:
        if not task.done():task.cancel()
        await asyncio.gather(task,return_exceptions=True)
