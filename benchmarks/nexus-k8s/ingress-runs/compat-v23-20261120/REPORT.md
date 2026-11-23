# OCI ingress run compat-v23-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 21.039 ms; download time: 0.040 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-78f595d77d-q87pp | 108.51 | 36.72 |
| osa/osa-proxy-6c6589b647-jskd4 | 351.96 | 46.82 |
| osa/osa-trivy-updater-c6b9bd58d-ld246 | 106.26 | 37.18 |
| osa/cross-osa-nginx-579d768bd6-9hrlf | 0.71 | 12.05 |
| osa/osa-postgres-0 | 286.15 | 631.24 |
| osa/osa-maven-worker-54cb9b54df-kcct4 | 117.05 | 38.0 |
| nexus/osa-ingress-nginx-7b5c4cfbc4-phrgp | 3.41 | 24.65 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 20.0 | 2347.54 |
