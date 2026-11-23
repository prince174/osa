# OCI ingress run compat-composer-versioned-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 29.901 ms; download time: 0.035 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-694d4bf96-z9knl | 453.8 | 91.04 |
| osa/osa-image-worker-5698f97974-v8n89 | 112.98 | 45.34 |
| osa/cross-osa-nginx-58877bf8b7-99f4j | 0.02 | 15.22 |
| osa/osa-trivy-updater-7b5d565df6-f7ljh | 101.63 | 104.43 |
| osa/osa-maven-worker-7c8d9cd89c-7vlxc | 117.82 | 49.95 |
| osa/osa-postgres-0 | 448.11 | 470.52 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 9.82 | 2215.87 |
| nexus/osa-ingress-nginx-7956959866-6klxf | 2.95 | 24.57 |
