"""Collect a bounded observation run from the two isolated pilot clusters."""

import argparse
import concurrent.futures
import datetime
import json
import pathlib
import subprocess
import time


def command(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=40)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-1000:])
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--osa-kubeconfig', required=True)
    parser.add_argument('--nexus-kubeconfig', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=int, default=7200)
    args = parser.parse_args()
    output = pathlib.Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    osa = ['kubectl', '--request-timeout=15s', '--kubeconfig', args.osa_kubeconfig, '-n', 'osa']
    nexus = ['kubectl', '--request-timeout=15s', '--kubeconfig', args.nexus_kubeconfig, '-n', 'osa']
    query = '''import json,os,urllib.request
def get(path):
 r=urllib.request.Request('http://127.0.0.1:8081/api/'+path,headers={'Authorization':'Bearer '+os.environ['OSA_ADMIN_TOKEN']})
 with urllib.request.urlopen(r,timeout=8) as response: return json.load(response)
print(json.dumps({name:get(name) for name in ['health','workers','statistics','schedulers']}))
'''
    started = datetime.datetime.now(datetime.timezone.utc)
    deadline = time.monotonic() + args.seconds
    samples = 0
    failures = 0
    print(json.dumps({'started_at': started.isoformat(), 'duration_seconds': args.seconds}), flush=True)
    with (output / 'samples.jsonl').open('a', encoding='utf-8') as log:
        while True:
            sample = {'date': datetime.datetime.now(datetime.timezone.utc).isoformat()}
            jobs = {
                'osa_pods': osa + ['get', 'pods', '-o', 'json'],
                'nexus_pods': nexus + ['get', 'pods', '-l', 'app in (benchmark-nexus,cross-nexus-nginx)', '-o', 'json'],
                'osa': osa + ['exec', 'deploy/osa-proxy', '--', 'python', '-c', query],
            }
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                futures = {name: pool.submit(command, cmd) for name, cmd in jobs.items()}
                for name, future in futures.items():
                    try:
                        sample[name] = future.result()
                    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
                        sample[name] = {'error': str(exc)}
                        failures += 1
            samples += 1
            log.write(json.dumps(sample, ensure_ascii=False) + '\n')
            log.flush()
            print(json.dumps({'sample': samples, 'date': sample['date'], 'collection_errors': failures}), flush=True)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(60, remaining))
    summary = {'started_at': started.isoformat(), 'finished_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
               'samples': samples, 'collection_errors': failures, 'requested_seconds': args.seconds}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()
