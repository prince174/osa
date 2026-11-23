# OCI ingress run digest-verify-20261120-b

Attempts: 1000; successful complete OCI pulls: 1000; concurrency: 128.

SHA-256 verified bytes: 4015000; HTTP requests: 3000.

p95: 776.07 ms; download time: 2.977 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-5bcddf6d98-lj79x | 299.65 | 69.4 |
| osa/cross-osa-nginx-9757db4d5-8v8g4 | 40.59 | 17.48 |
| osa/osa-maven-worker-76f54596d8-v5fnv | 64.51 | 44.12 |
| osa/osa-trivy-updater-7b7c6c45ff-nj7qq | 48.74 | 41.66 |
| osa/osa-image-worker-6b89845879-plqpf | 55.18 | 40.04 |
| osa/osa-postgres-0 | 101.61 | 617.24 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 1531.45 | 2005.98 |
| nexus/osa-ingress-nginx-79779d7778-clxn9 | 49.4 | 33.38 |
| osa/osa-load-digest-verify-20261120-b | 0 | 0 |
