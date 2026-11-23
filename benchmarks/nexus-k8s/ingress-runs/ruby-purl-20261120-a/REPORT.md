# OCI ingress run ruby-purl-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 83970324; HTTP requests: 12.

p95: 8178.247 ms; download time: 8.507 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-59567484-6mdgq | 192.3 | 100.05 |
| osa/cross-osa-nginx-5d8b4bd5cb-2rvg2 | 49.72 | 14.5 |
| osa/osa-proxy-7dd984784f-r9lm7 | 406.14 | 62.82 |
| osa/osa-trivy-updater-6c4f756498-q525k | 141.7 | 112.92 |
| osa/osa-maven-worker-b9897d5d7-tttnx | 144.94 | 46.4 |
| osa/osa-postgres-0 | 24.63 | 366.25 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 143.96 | 1792.2 |
| nexus/osa-ingress-nginx-7b744d8cbb-gh5tn | 4.8 | 26.18 |
| osa/osa-load-ruby-purl-20261120-a | 0 | 0 |
