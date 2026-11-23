# OCI ingress run digest-control-20261121-a

Attempts: 1000; successful complete OCI pulls: 1000; concurrency: 128.

SHA-256 verified bytes: 4015000; HTTP requests: 3000.

p95: 318.996 ms; download time: 1.375 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-6d75c89bf5-7wlw7 | 38.22 | 19.8 |
| osa/osa-load-digest-control-20261121-a | 0 | 0 |
| osa/osa-maven-worker-59c99c57db-l4fpx | 190.49 | 46.53 |
| osa/osa-image-worker-7976d9bfcf-rgnlj | 167.67 | 40.62 |
| osa/osa-proxy-5ddf6c87c9-r2x9x | 574.38 | 70.77 |
| osa/osa-postgres-0 | 686.8 | 594.02 |
| osa/osa-trivy-updater-ddfc885f7-8pmp8 | 170.88 | 41.86 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 3.78 | 3014.75 |
| nexus/osa-ingress-nginx-5c8bfcb6bc-wv99n | 73.56 | 40.21 |
