# OCI ingress run compat-v31-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 285.615 ms; download time: 0.289 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-688db8d8bd-97qbm | 121.21 | 36.62 |
| osa/osa-postgres-0 | 59.84 | 392.21 |
| osa/osa-trivy-updater-75b6f8f46c-whsm2 | 90.33 | 35.26 |
| osa/osa-proxy-bd74469df-gj5qv | 406.37 | 38.39 |
| osa/osa-image-worker-5fc586df79-bz8j2 | 111.75 | 35.23 |
| osa/cross-osa-nginx-5bfc7b5f66-d8p5s | 0.02 | 11.27 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 3.35 | 2558.87 |
| nexus/osa-ingress-nginx-68d5999b87-vn24q | 4.18 | 22.92 |
