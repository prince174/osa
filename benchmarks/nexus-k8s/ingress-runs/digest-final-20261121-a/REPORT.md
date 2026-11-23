# OCI ingress run digest-final-20261121-a

Attempts: 1000; successful complete OCI pulls: 1000; concurrency: 128.

SHA-256 verified bytes: 4015000; HTTP requests: 3000.

p95: 243.038 ms; download time: 1.263 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-b8db8fc75-96hhr | 274.1 | 100.57 |
| osa/cross-osa-nginx-f96574f6d-4nwv4 | 32.4 | 19.93 |
| osa/osa-trivy-updater-66b7fd98cc-n2lnj | 70.03 | 44.83 |
| osa/osa-maven-worker-55c58f6dc8-5wzkc | 79.52 | 53.4 |
| osa/osa-postgres-0 | 100.67 | 240.27 |
| osa/osa-image-worker-75b485f987-5hfvw | 60.35 | 46.23 |
| nexus/osa-ingress-nginx-889458968-h9z45 | 74.97 | 33.61 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 412.29 | 2894.91 |
| osa/osa-load-digest-final-20261121-a | 0 | 0 |
