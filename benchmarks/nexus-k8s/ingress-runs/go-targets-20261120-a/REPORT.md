# OCI ingress run go-targets-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 128778028; HTTP requests: 14.

p95: 21890.707 ms; download time: 22.395 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-5bcfc66bb5-xqptz | 495.99 | 89.5 |
| osa/osa-proxy-5cf5f89d56-m8r26 | 508.23 | 38.71 |
| osa/osa-trivy-updater-7d7f6ff5fc-psrmn | 150.42 | 35.69 |
| osa/osa-postgres-0 | 23.13 | 852.51 |
| osa/osa-maven-worker-649fbf446b-gmj6b | 151.73 | 35.55 |
| osa/cross-osa-nginx-57f4d965bd-l5jfk | 51.51 | 11.87 |
| nexus/osa-ingress-nginx-5d9db6bd7d-gmp45 | 44.86 | 31.45 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 153.1 | 1912.26 |
| osa/osa-load-go-targets-20261120-a | 39.99 | 27.53 |
