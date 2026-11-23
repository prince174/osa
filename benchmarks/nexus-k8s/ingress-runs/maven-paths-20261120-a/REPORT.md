# OCI ingress run maven-paths-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 361424516; HTTP requests: 24.

p95: 52212.879 ms; download time: 53.573 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-trivy-updater-7484fb7674-b4vp6 | 108.67 | 37.3 |
| osa/cross-osa-nginx-569d97566d-g467b | 71.58 | 11.69 |
| osa/osa-image-worker-bdb77d5b-fhld8 | 546.2 | 75.91 |
| osa/osa-postgres-0 | 57.16 | 343.66 |
| osa/osa-proxy-567479c59c-2srt5 | 405.2 | 44.36 |
| osa/osa-maven-worker-648d45ffb7-g57ms | 114.9 | 39.74 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 144.48 | 2673.31 |
| nexus/osa-ingress-nginx-c86fc5b9b-mszvf | 131.74 | 24.2 |
| osa/osa-load-maven-paths-20261120-a | 58.5 | 67.16 |
