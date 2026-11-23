# OCI ingress run digest-control-20261120-d

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 90.028 ms; download time: 0.111 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 43.33 | 409.6 |
| osa/osa-maven-worker-bb749f9fb-g7pjp | 107.65 | 46.6 |
| osa/osa-proxy-8656c6b794-h865b | 350.03 | 57.86 |
| osa/cross-osa-nginx-7df98c6bf5-x9ccg | 0.19 | 16.48 |
| osa/osa-trivy-updater-7dc46b5fb7-vwk55 | 93.55 | 43.21 |
| osa/osa-image-worker-65fc5df667-mcslb | 104.62 | 43.64 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 16.12 | 2495.72 |
| nexus/osa-ingress-nginx-596cbcb999-6pwbt | 2.24 | 25.86 |
