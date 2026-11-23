# OCI ingress run compat-v18-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 24.699 ms; download time: 0.028 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 229.5 | 586.51 |
| osa/osa-maven-worker-6fd6cd976c-g75sc | 44.84 | 37.56 |
| osa/osa-trivy-updater-5b6448dd8b-btzx6 | 39.45 | 36.47 |
| osa/cross-osa-nginx-69df759bdd-rjdxg | 0.2 | 11.43 |
| osa/osa-image-worker-5db96fd68d-frnd4 | 45.5 | 36.58 |
| osa/osa-proxy-7775647989-z9h6t | 186.95 | 41.11 |
| nexus/osa-ingress-nginx-6b68495868-mzjgj | 2.01 | 22.39 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 4.24 | 2626.31 |
