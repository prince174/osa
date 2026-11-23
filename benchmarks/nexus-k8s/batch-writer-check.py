import asyncio
import threading
import durable_spool


class Journal:
    def __init__(self, fail=False):
        self.started = threading.Event()
        self.commit = threading.Event()
        self.calls = 0
        self.rows = []
        self.fail = fail

    def put_many(self, rows):
        self.calls += 1
        self.started.set()
        self.commit.wait(5)
        if self.fail:
            raise durable_spool.SpoolUnavailable('test disk failure')
        self.rows.extend(rows)


async def main():
    journal = Journal()
    writer = durable_spool.BatchWriter(journal)
    task = asyncio.create_task(writer.run())
    requests = [asyncio.create_task(writer.append({'id':i})) for i in range(100)]
    for _ in range(100):
        if journal.started.is_set():
            break
        await asyncio.sleep(.005)
    assert journal.started.is_set() and not any(r.done() for r in requests)
    journal.commit.set()
    await asyncio.wait_for(asyncio.gather(*requests),5)
    assert len(journal.rows)==100 and journal.calls<10
    task.cancel();await asyncio.gather(task,return_exceptions=True)
    journal = Journal(fail=True);journal.commit.set()
    writer = durable_spool.BatchWriter(journal)
    task = asyncio.create_task(writer.run())
    outcomes = await asyncio.gather(*(writer.append({'id':i}) for i in range(20)),return_exceptions=True)
    assert all(isinstance(r,durable_spool.SpoolUnavailable) for r in outcomes) and not journal.rows
    task.cancel();await asyncio.gather(task,return_exceptions=True)
    print('PASS group commit batches requests, never acknowledges before persistence, propagates disk failure')


asyncio.run(main())
