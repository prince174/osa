# OCI ingress run compat-composer-links

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 16.173 ms; download time: 0.019 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-57b5bc7986-sng7n | 0.37 | 17.04 |
| osa/osa-proxy-9d44484b8-k78xp | 430.08 | 68.32 |
| osa/osa-maven-worker-6b5685b7d9-l7cjq | 120.26 | 44.93 |
| osa/osa-postgres-0 | 283.93 | 500.34 |
| osa/osa-trivy-updater-b9c89bb7b-5dmk2 | 115.41 | 40.42 |
| osa/osa-image-worker-78d854c4d6-9k9xx | 114.77 | 42.61 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.2 | 2777.98 |
| nexus/osa-ingress-nginx-64c576c965-lsvhl | 3.05 | 26.99 |
