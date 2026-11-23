"""Finalize the already launched v13 run; never deploy or change workloads."""
import json
from pathlib import Path
import time

root = Path(__file__).resolve().parent
run = 'million-20261120-c'
result_path = root / 'ingress-runs' / run / 'result.json'
for _ in range(1440):
    try:
        result = json.loads(result_path.read_text(encoding='utf-8'))
        if 'resource_peaks' in result:
            break
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    time.sleep(30)
else:
    raise RuntimeError('No terminal collected result after 12 hours; preserve active marker for inspection')

marker_path = root / 'ACTIVE-RUN.json'
marker = json.loads(marker_path.read_text(encoding='utf-8-sig'))
if marker.get('run') == run:
    marker.update(state='complete' if result['pass'] else 'failed',
                  **{'pass': result['pass'], 'avoid_deployment_until_terminal': False})
    marker_path.write_text(json.dumps(marker, indent=2), encoding='utf-8')
summary = (f"Run {run}: PASS={result['pass']}; attempts={result['count']}; "
           f"HTTP outcomes={result['outcomes']}; concurrency={result['peak_in_flight']}; "
           f"p95={result['latency_ms']['p95']} ms; reconciliation={result['reconciliation']}. "
           "Digest cache reused; this is not one million Trivy executions.")
with (root / 'INGRESS-DIGEST.md').open('a', encoding='utf-8') as output:
    output.write('\n\n' + summary + f' [Evidence](ingress-runs/{run}/result.json).\n')
page = root.parent.parent / 'docs' / 'osa-proxy-map.html'
content = page.read_text(encoding='utf-8')
start = content.find('<p id="million-v13-live">')
end = content.find('</p>', start)
if start >= 0 and end >= 0:
    import html
    replacement = '<p id="million-v13-live">' + html.escape(summary) + '</p>'
    page.write_text(content[:start] + replacement + content[end + 4:], encoding='utf-8')
print(summary, flush=True)
