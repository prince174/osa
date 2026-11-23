# OCI ingress run go-purl-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 166581622; HTTP requests: 14.

p95: 11981.349 ms; download time: 12.789 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 23.73 | 833.23 |
| osa/cross-osa-nginx-5d8b4bd5cb-2rvg2 | 41.77 | 14.21 |
| osa/osa-proxy-7dd984784f-r9lm7 | 470.42 | 72.28 |
| osa/osa-maven-worker-b9897d5d7-tttnx | 61.69 | 46.45 |
| osa/osa-trivy-updater-6c4f756498-q525k | 106.12 | 105.48 |
| osa/osa-image-worker-59567484-6mdgq | 381.56 | 103.44 |
| nexus/osa-ingress-nginx-7b744d8cbb-gh5tn | 4.4 | 26.36 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 311.67 | 1873.93 |
| osa/osa-load-go-purl-20261120-a | 0 | 0 |
