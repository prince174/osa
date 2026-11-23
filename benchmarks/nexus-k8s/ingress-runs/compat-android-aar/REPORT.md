# OCI ingress run compat-android-aar

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 13.265 ms; download time: 0.016 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-6b5685b7d9-l7cjq | 205.94 | 48.02 |
| osa/osa-image-worker-78d854c4d6-9k9xx | 191.63 | 42.89 |
| osa/osa-trivy-updater-b9c89bb7b-5dmk2 | 190.82 | 40.96 |
| osa/osa-proxy-9d44484b8-k78xp | 671.55 | 69.4 |
| osa/cross-osa-nginx-57b5bc7986-sng7n | 0.07 | 16.97 |
| osa/osa-postgres-0 | 59.49 | 490.96 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 4.79 | 2779.17 |
| nexus/osa-ingress-nginx-64c576c965-lsvhl | 1.59 | 26.77 |
