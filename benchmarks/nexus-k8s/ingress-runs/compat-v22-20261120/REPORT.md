# OCI ingress run compat-v22-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 19.749 ms; download time: 0.023 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-8656c6b794-h865b | 411.32 | 74.33 |
| osa/osa-postgres-0 | 43.82 | 630.85 |
| osa/osa-trivy-updater-7dc46b5fb7-vwk55 | 102.7 | 37.41 |
| osa/cross-osa-nginx-7df98c6bf5-x9ccg | 0.26 | 12.78 |
| osa/osa-maven-worker-bb749f9fb-g7pjp | 108.71 | 39.96 |
| osa/osa-image-worker-65fc5df667-mcslb | 110.99 | 38.94 |
| nexus/osa-ingress-nginx-596cbcb999-6pwbt | 8.66 | 22.97 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 15.39 | 2573.89 |
