# OCI ingress run compat-composer-import-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 25.089 ms; download time: 0.029 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-7c8d9cd89c-7vlxc | 134.59 | 37.65 |
| osa/osa-trivy-updater-7b5d565df6-f7ljh | 122.64 | 36.05 |
| osa/osa-postgres-0 | 237.58 | 620.54 |
| osa/osa-image-worker-5698f97974-v8n89 | 127.1 | 36.53 |
| osa/cross-osa-nginx-58877bf8b7-99f4j | 0.52 | 10.94 |
| osa/osa-proxy-694d4bf96-z9knl | 518.87 | 44.5 |
| nexus/osa-ingress-nginx-7956959866-6klxf | 4.46 | 23.04 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 6.5 | 2924.81 |
