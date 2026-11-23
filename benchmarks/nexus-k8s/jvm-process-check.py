"""Linux container tests: timeout, pipe bounds, cancellation and no orphan child."""
import asyncio
import io
import json
import os
import sys
import zipfile
sys.path.insert(0,'/test/prototypes')
import jvm_parser_process as worker
from jvm_archive_inventory import inventory, Limits


async def main():
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w') as archive:
        archive.writestr('META-INF/maven/org.example/fixture/pom.properties','groupId=org.example\nartifactId=fixture\nversion=1.0\n')
    blob=buffer.getvalue()
    assert await worker.parse(blob,'fixture.jar',Limits())==inventory(blob,'fixture.jar')
    pids=[]
    def gone(pid):
        try:
            os.kill(pid,0)
        except ProcessLookupError:
            return True
        return False
    try:
        await worker._run([sys.executable,'-c','import time;time.sleep(30)'],b'',timeout=.1,on_start=pids.append)
    except TimeoutError:
        pass
    else:
        raise AssertionError('Sleeping parser was not killed')
    assert gone(pids[-1])
    for stream in ('stdout','stderr'):
        try:
            await worker._run([sys.executable,'-c',f'import sys;sys.{stream}.write("x"*1000000)'],b'',output_limit=1000,on_start=pids.append)
        except ValueError:
            pass
        else:
            raise AssertionError('Output budget ignored')
        assert gone(pids[-1])
    started=asyncio.Event()
    def observe(pid):
        pids.append(pid);started.set()
    task=asyncio.create_task(worker._run([sys.executable,'-c','import time;time.sleep(30)'],b'',on_start=observe))
    await started.wait();task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError('Cancellation ignored')
    assert gone(pids[-1])
    try:
        await worker._run([sys.executable,'-c','raise SystemExit(7)'],b'',on_start=pids.append)
    except RuntimeError as error:
        assert 'exited 7' in str(error)
    else:
        raise AssertionError('Failed process accepted')
    assert gone(pids[-1])
    assert await worker.parse(blob,'fixture.jar',Limits())==inventory(blob,'fixture.jar')
    print(json.dumps({'pass':True,'timeout_killed_reaped':True,'stdout_stderr_bounds':True,
                      'cancellation_killed_reaped':True,'nonzero_exit_refused':True,'valid_parse_after_failures':True}))


asyncio.run(main())
