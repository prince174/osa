# OCI ingress run compat-v30-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 18.663 ms; download time: 0.022 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-9bf54697c-jj8cx | 116.11 | 36.06 |
| osa/cross-osa-nginx-8484447646-qq786 | 0.35 | 11.71 |
| osa/osa-postgres-0 | 53.17 | 516.61 |
| osa/osa-proxy-6c7db764fc-rz6pv | 441.2 | 47.58 |
| osa/osa-trivy-updater-56b7d99ddc-45jt5 | 113.65 | 35.59 |
| osa/osa-maven-worker-577c44b776-xwfvw | 124.95 | 37.84 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.08 | 3039.5 |
| nexus/osa-ingress-nginx-f4486d8c6-mqdh5 | 3.03 | 23.99 |
