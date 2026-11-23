# OCI ingress run compat-v13-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 3948.031 ms; download time: 3.978 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-trivy-updater-7b7c6c45ff-nj7qq | 43.72 | 36.3 |
| osa/osa-maven-worker-76f54596d8-v5fnv | 53.29 | 37.69 |
| osa/osa-proxy-5bcddf6d98-lj79x | 186.01 | 54.95 |
| osa/cross-osa-nginx-6448496df9-rnqdx | 0.57 | 16.89 |
| osa/osa-image-worker-6b89845879-plqpf | 43.45 | 36.65 |
| osa/osa-postgres-0 | 26.41 | 621.05 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 11.63 | 1902.84 |
| nexus/osa-ingress-nginx-6d89bcf746-2m6vk | 1.91 | 25.34 |
