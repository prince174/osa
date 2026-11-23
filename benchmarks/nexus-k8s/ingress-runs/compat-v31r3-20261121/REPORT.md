# OCI ingress run compat-v31r3-20261121

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 27.237 ms; download time: 0.031 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-554496cd8d-wjlv7 | 0.2 | 11.02 |
| osa/osa-proxy-84b4bbf49b-t5z7g | 450.99 | 43.48 |
| osa/osa-postgres-0 | 269.41 | 610.67 |
| osa/osa-trivy-updater-5545bdbfdd-k2wrl | 90.84 | 35.28 |
| osa/osa-maven-worker-7ff8f6d965-7d7jc | 112.33 | 37.29 |
| osa/osa-image-worker-6b4ffbfb78-8ns4c | 91.98 | 36.11 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 67.92 | 2924.59 |
| nexus/osa-ingress-nginx-65f99478dd-n7dmp | 2.34 | 22.8 |
