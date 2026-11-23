# OCI ingress run maven-oci-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 361885344; HTTP requests: 24.

p95: 60835.141 ms; download time: 62.415 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-trivy-updater-5c899cbb57-md9qc | 157.05 | 43.16 |
| osa/osa-image-worker-6d765d4c45-jkqtg | 540.17 | 128.36 |
| osa/osa-proxy-7c97749956-dg5wb | 758.51 | 67.71 |
| osa/osa-maven-worker-545557659d-6gjfd | 172.94 | 47.12 |
| osa/osa-postgres-0 | 57.69 | 405.81 |
| osa/cross-osa-nginx-54f58bcfb6-tq8d2 | 101.92 | 15.67 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 186.65 | 2853.64 |
| nexus/osa-ingress-nginx-56d5457f8c-d4qqk | 118.63 | 27.22 |
| osa/osa-load-maven-oci-20261120-a | 69.45 | 49.39 |
