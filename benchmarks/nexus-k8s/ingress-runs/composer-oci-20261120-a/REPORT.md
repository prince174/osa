# OCI ingress run composer-oci-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 111220470; HTTP requests: 36.

p95: 30667.289 ms; download time: 31.185 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 63.71 | 475.79 |
| osa/osa-image-worker-6d765d4c45-jkqtg | 382.3 | 85.93 |
| osa/osa-trivy-updater-5c899cbb57-md9qc | 112.86 | 40.58 |
| osa/osa-proxy-7c97749956-dg5wb | 456.13 | 57.22 |
| osa/osa-maven-worker-545557659d-6gjfd | 115.05 | 44.42 |
| osa/cross-osa-nginx-54f58bcfb6-tq8d2 | 31.05 | 14.46 |
| nexus/osa-ingress-nginx-56d5457f8c-d4qqk | 10.95 | 23.31 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 74.47 | 2584.11 |
| osa/osa-load-composer-oci-20261120-a | 40.74 | 40.21 |
