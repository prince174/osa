# OCI ingress run compat-v32-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 69.53 ms; download time: 0.073 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 275.34 | 621.67 |
| osa/osa-proxy-b8db8fc75-96hhr | 127.43 | 65.82 |
| osa/cross-osa-nginx-f96574f6d-4nwv4 | 0.33 | 10.85 |
| osa/osa-trivy-updater-66b7fd98cc-n2lnj | 51.74 | 36.04 |
| osa/osa-maven-worker-55c58f6dc8-5wzkc | 37.11 | 37.06 |
| osa/osa-image-worker-75b485f987-5hfvw | 43.08 | 36.42 |
| nexus/osa-ingress-nginx-889458968-h9z45 | 2.96 | 22.05 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.58 | 2884.94 |
