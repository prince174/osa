# OCI ingress run compat-composer-index-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 612.309 ms; download time: 0.615 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-58877bf8b7-99f4j | 0.17 | 15.32 |
| osa/osa-maven-worker-7c8d9cd89c-7vlxc | 75.82 | 48.99 |
| osa/osa-trivy-updater-7b5d565df6-f7ljh | 39.05 | 111.68 |
| osa/osa-postgres-0 | 308.05 | 410.42 |
| osa/osa-proxy-694d4bf96-z9knl | 266.54 | 72.7 |
| osa/osa-image-worker-5698f97974-v8n89 | 29.72 | 44.91 |
| nexus/osa-ingress-nginx-7956959866-6klxf | 2.85 | 24.41 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 4.47 | 2235.3 |
