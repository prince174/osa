# OCI ingress run compat-v26-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 25.297 ms; download time: 0.047 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-569586bbc9-q7vk4 | 114.9 | 34.94 |
| osa/osa-postgres-0 | 67.28 | 336.39 |
| osa/osa-proxy-54b98b54b-9jxvm | 407.05 | 39.15 |
| osa/osa-trivy-updater-dc8478555-t25ck | 112.03 | 35.2 |
| osa/cross-osa-nginx-6ffdd7f4dd-k58rm | 0.02 | 10.51 |
| osa/osa-maven-worker-758d4df684-fnrj5 | 120.85 | 35.89 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.24 | 2845.21 |
| nexus/osa-ingress-nginx-58854f8998-xj5rd | 18.09 | 21.61 |
