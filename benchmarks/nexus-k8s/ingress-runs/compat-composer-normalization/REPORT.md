# OCI ingress run compat-composer-normalization

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 27.149 ms; download time: 0.030 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-58877bf8b7-99f4j | 0.36 | 15.25 |
| osa/osa-proxy-694d4bf96-z9knl | 423.07 | 79.19 |
| osa/osa-maven-worker-7c8d9cd89c-7vlxc | 96.26 | 50.74 |
| osa/osa-postgres-0 | 382.21 | 523.45 |
| osa/osa-image-worker-5698f97974-v8n89 | 109.18 | 45.5 |
| osa/osa-trivy-updater-7b5d565df6-f7ljh | 105.76 | 94.23 |
| nexus/osa-ingress-nginx-7956959866-6klxf | 3.44 | 24.94 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.07 | 2425.12 |
| osa/osa-load-compat-composer-normalization | 0 | 0 |
