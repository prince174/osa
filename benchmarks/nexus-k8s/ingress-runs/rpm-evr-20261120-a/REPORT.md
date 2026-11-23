# OCI ingress run rpm-evr-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 143391568; HTTP requests: 6.

p95: 9919.645 ms; download time: 10.425 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-649f7b6b4-lbkhl | 476.23 | 41.7 |
| osa/osa-maven-worker-f784cc9b6-n82dz | 126.42 | 36.42 |
| osa/cross-osa-nginx-6c796f4c7d-nq9rm | 80.52 | 11.84 |
| osa/osa-image-worker-6b9567777c-lrz96 | 425.21 | 70.41 |
| osa/osa-postgres-0 | 69.21 | 341.87 |
| osa/osa-trivy-updater-74554bb4c7-jsrxk | 114.24 | 34.98 |
| nexus/osa-ingress-nginx-d656b449c-86sp5 | 78.98 | 21.58 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 135.56 | 3415.48 |
| nexus/osa-ingress-nginx-5966954b57-jbck5 | 17.58 | 12.5 |
| nexus/osa-ingress-nginx-5b799c4bf-tj4j6 | 1.67 | 11.91 |
| osa/osa-load-rpm-evr-20261120-a | 119.85 | 65.61 |
