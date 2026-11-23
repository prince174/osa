# OCI ingress run compat-v17-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 33.162 ms; download time: 0.036 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-5bf64f6b84-5v2fh | 151.8 | 39.22 |
| osa/osa-postgres-0 | 34.02 | 496.96 |
| osa/osa-image-worker-79c544b59f-vtgqf | 146.67 | 37.42 |
| osa/cross-osa-nginx-5b9d86764-75n6q | 0.27 | 17.4 |
| osa/osa-proxy-7b7d7bb9b6-8mh2j | 460.42 | 56.22 |
| osa/osa-trivy-updater-698d8bdc7f-rvpc7 | 122.56 | 36.76 |
| nexus/osa-ingress-nginx-79c48bddd-dgn9d | 1.94 | 31.88 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.15 | 2633.84 |
