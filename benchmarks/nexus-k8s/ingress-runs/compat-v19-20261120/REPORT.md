# OCI ingress run compat-v19-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 61.369 ms; download time: 0.066 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-5db4679999-zrnvf | 0.35 | 16.73 |
| osa/osa-image-worker-595cd76cd5-5jmmb | 75.32 | 37.0 |
| osa/osa-trivy-updater-755896887c-lqqkc | 81.09 | 37.09 |
| osa/osa-postgres-0 | 51.29 | 545.55 |
| osa/osa-maven-worker-757987dc4b-qjpmx | 93.33 | 37.97 |
| osa/osa-proxy-7bc49f87fb-k7cl2 | 361.19 | 94.34 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 45.84 | 2807.41 |
| nexus/osa-ingress-nginx-55cb9578b6-w86hm | 3.68 | 25.98 |
