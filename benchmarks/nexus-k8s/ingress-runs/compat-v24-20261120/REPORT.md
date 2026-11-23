# OCI ingress run compat-v24-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 16.623 ms; download time: 0.031 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-545557659d-6gjfd | 76.47 | 35.9 |
| osa/osa-trivy-updater-5c899cbb57-md9qc | 90.65 | 34.8 |
| osa/osa-postgres-0 | 61.06 | 506.44 |
| osa/osa-image-worker-6d765d4c45-jkqtg | 87.58 | 34.89 |
| osa/osa-proxy-7c97749956-dg5wb | 265.49 | 67.37 |
| osa/cross-osa-nginx-54f58bcfb6-tq8d2 | 7.16 | 11.63 |
| nexus/osa-ingress-nginx-59b59fdc94-tqrvl | 1.32 | 16.59 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.82 | 2606.0 |
| nexus/osa-ingress-nginx-56d5457f8c-d4qqk | 30.91 | 22.34 |
