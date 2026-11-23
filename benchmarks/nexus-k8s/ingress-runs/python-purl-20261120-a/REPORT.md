# OCI ingress run python-purl-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 33884574; HTTP requests: 12.

p95: 5968.817 ms; download time: 6.162 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-b9897d5d7-tttnx | 98.62 | 44.72 |
| osa/cross-osa-nginx-5d8b4bd5cb-2rvg2 | 19.73 | 15.79 |
| osa/osa-proxy-7dd984784f-r9lm7 | 322.9 | 50.9 |
| osa/osa-image-worker-59567484-6mdgq | 200.22 | 51.29 |
| osa/osa-postgres-0 | 23.4 | 700.75 |
| osa/osa-trivy-updater-6c4f756498-q525k | 95.94 | 45.86 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 494.29 | 1811.23 |
| nexus/osa-ingress-nginx-7b744d8cbb-gh5tn | 16.6 | 26.55 |
| osa/osa-load-python-purl-20261120-a | 0 | 0 |
