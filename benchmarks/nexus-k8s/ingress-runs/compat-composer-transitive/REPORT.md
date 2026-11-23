# OCI ingress run compat-composer-transitive

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 26.034 ms; download time: 0.029 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-9d44484b8-k78xp | 234.94 | 50.31 |
| osa/osa-image-worker-78d854c4d6-9k9xx | 72.91 | 36.51 |
| osa/osa-trivy-updater-b9c89bb7b-5dmk2 | 54.79 | 36.32 |
| osa/osa-maven-worker-6b5685b7d9-l7cjq | 45.69 | 37.63 |
| osa/cross-osa-nginx-57b5bc7986-sng7n | 0.01 | 12.21 |
| osa/osa-postgres-0 | 352.31 | 519.21 |
| nexus/osa-ingress-nginx-64c576c965-lsvhl | 3.26 | 26.07 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 4.63 | 2393.12 |
