# OCI ingress run compat-v21-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 28.909 ms; download time: 0.032 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-579d4777c-tznz9 | 117.98 | 45.41 |
| osa/osa-postgres-0 | 36.19 | 681.41 |
| osa/cross-osa-nginx-5b46b76d84-cclbn | 0.32 | 11.67 |
| osa/osa-maven-worker-844485f7f5-jmbnp | 62.94 | 38.23 |
| osa/osa-image-worker-5f7bd4b78d-gdmm4 | 59.24 | 37.63 |
| osa/osa-trivy-updater-84f6c7b598-tkg5c | 60.82 | 37.36 |
| nexus/osa-ingress-nginx-5679bf444d-wmj9b | 3.22 | 22.49 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 8.98 | 2907.14 |
