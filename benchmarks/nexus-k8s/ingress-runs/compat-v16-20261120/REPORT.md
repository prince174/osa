# OCI ingress run compat-v16-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 29.085 ms; download time: 0.033 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-b6b9bc878-5xbzb | 154.07 | 37.6 |
| osa/osa-trivy-updater-5546b4659b-xb6fm | 161.05 | 37.65 |
| osa/osa-postgres-0 | 33.84 | 558.73 |
| osa/osa-proxy-56557f6b4c-cf2ls | 438.64 | 55.79 |
| osa/cross-osa-nginx-9478ddb94-drwq8 | 0.13 | 16.31 |
| osa/osa-maven-worker-6564df86cc-bs457 | 157.56 | 38.71 |
| nexus/osa-ingress-nginx-7c8c898878-d8fj9 | 1.9 | 26.33 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 3.42 | 2626.87 |
