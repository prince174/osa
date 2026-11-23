# OCI ingress run almalinux-rpm-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 72498074; HTTP requests: 6.

p95: 14390.347 ms; download time: 14.766 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-trivy-updater-85c847c684-vdvlt | 117.96 | 42.43 |
| osa/cross-osa-nginx-76598b6445-pljp8 | 32.15 | 11.58 |
| osa/osa-postgres-0 | 61.21 | 329.62 |
| osa/osa-maven-worker-7f9685c9b9-sj8p2 | 126.37 | 42.2 |
| osa/osa-proxy-6897dbc987-bxrzf | 414.97 | 55.01 |
| osa/osa-image-worker-b9468cc6b-bddsc | 244.88 | 78.69 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 102.19 | 3196.23 |
| nexus/osa-ingress-nginx-5b799c4bf-tj4j6 | 31.66 | 28.11 |
| osa/osa-load-almalinux-rpm-20261120-a | 0 | 0 |
