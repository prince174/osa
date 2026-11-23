# OCI ingress run million-20261120-c

Attempts: 1000000; successful complete OCI pulls: 1000000; concurrency: 128.

SHA-256 verified bytes: 4015000000; HTTP requests: 3000000.

p95: 260.985 ms; download time: 1198.669 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-load-million-20261120-c | 903.99 | 54.13 |
| osa/osa-image-worker-6b89845879-plqpf | 151.83 | 44.66 |
| osa/osa-postgres-0 | 897.21 | 627.9 |
| osa/osa-proxy-5bcddf6d98-lj79x | 843.97 | 347.3 |
| osa/cross-osa-nginx-9757db4d5-8v8g4 | 212.76 | 23.05 |
| osa/osa-trivy-updater-7b7c6c45ff-nj7qq | 145.88 | 44.62 |
| osa/osa-maven-worker-76f54596d8-v5fnv | 151.47 | 48.68 |
| nexus/osa-ingress-nginx-79779d7778-clxn9 | 641.1 | 38.69 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5103.71 | 2101.12 |
