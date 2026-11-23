# OCI ingress run repository-load-20261121-a

Attempts: 10000; successful complete OCI pulls: 10000; concurrency: 48.

SHA-256 verified bytes: 40150000; HTTP requests: 30000.

p95: 91.885 ms; download time: 12.452 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-load-repository-load-20261121-a | 778.15 | 33.19 |
| osa/osa-image-worker-75b485f987-5hfvw | 211.74 | 41.44 |
| osa/osa-trivy-updater-66b7fd98cc-n2lnj | 206.74 | 42.03 |
| osa/osa-maven-worker-55c58f6dc8-5wzkc | 218.09 | 46.18 |
| osa/osa-postgres-0 | 967.69 | 615.73 |
| osa/osa-proxy-b8db8fc75-96hhr | 843.07 | 103.32 |
| osa/cross-osa-nginx-f96574f6d-4nwv4 | 140.18 | 16.14 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 1468.91 | 2789.32 |
| nexus/osa-ingress-nginx-889458968-h9z45 | 247.64 | 27.02 |
