"""Experimental killable parser process with Linux rlimits and bounded pipes.

Resource isolation only; this does not create a network/filesystem sandbox.
"""
import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import sys


async def _run(command, payload, timeout=15, output_limit=16*1024*1024, on_start=None):
    process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    tasks = []
    try:
        if on_start is not None:
            on_start(process.pid)
        async def send():
            try:
                for offset in range(0,len(payload),64*1024):
                    process.stdin.write(payload[offset:offset+64*1024])
                    await process.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                process.stdin.close()
        async def receive(stream, maximum):
            chunks, size = [], 0
            while True:
                chunk=await stream.read(min(64*1024,maximum-size+1))
                if not chunk:
                    return b''.join(chunks)
                size+=len(chunk)
                if size>maximum:
                    raise ValueError('Parser output limit exceeded')
                chunks.append(chunk)
        tasks = [asyncio.create_task(send()), asyncio.create_task(receive(process.stdout,output_limit)),
                 asyncio.create_task(receive(process.stderr,64*1024)), asyncio.create_task(process.wait())]
        async with asyncio.timeout(timeout):
            _, stdout, stderr, status = await asyncio.gather(*tasks)
        if status:
            raise RuntimeError('Parser process exited '+str(status)+': '+stderr.decode(errors='replace')[:1000])
        return stdout
    finally:
        if process.returncode is None:
            process.kill()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        await process.wait()


async def parse(blob, name, limits):
    command=[sys.executable,'-I',str(Path(__file__).resolve()),'--child',name,
             json.dumps(asdict(limits),separators=(',',':'))]
    output=await _run(command,blob)
    result=json.loads(output)
    if not isinstance(result,dict):
        raise ValueError('Invalid parser process result')
    return result


def child():
    # Fail explicitly on unsupported hosts instead of silently dropping isolation.
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(256*1024*1024,256*1024*1024))
    resource.setrlimit(resource.RLIMIT_CPU,(5,5))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
    resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from jvm_archive_inventory import inventory, Limits
    limits=Limits(**json.loads(sys.argv[3]))
    blob=sys.stdin.buffer.read(limits.archive_bytes+1)
    if len(blob)>limits.archive_bytes:
        raise ValueError('Parser input limit exceeded')
    result=inventory(blob,sys.argv[2],limits)
    sys.stdout.write(json.dumps(result,separators=(',',':')))


if __name__=='__main__':
    if len(sys.argv)!=4 or sys.argv[1]!='--child':
        raise SystemExit('Internal parser process only')
    child()
