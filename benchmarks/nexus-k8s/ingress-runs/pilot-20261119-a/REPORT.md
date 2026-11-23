# OCI ingress run pilot-20261119-a

Attempts: 1000; successful complete OCI pulls: 1000; concurrency: 48.

SHA-256 verified bytes: 4015000; HTTP requests: 3000.

p95: 673.537 ms; download time: 10.628 s.

Reconciliation: {"missing": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-proxy-6c7f6ff5cb-mdvql | 147.18 | 65.4 |
| osa/cross-osa-nginx-76f5c99c8b-9s7cj | 0.02 | 24.28 |
| osa/osa-trivy-updater-9d7bc7976-r9whn | 90.76 | 35.37 |
| osa/osa-maven-worker-5b6f645949-vrsk6 | 91.79 | 35.54 |
| osa/osa-image-worker-7b6b6b84c6-gflts | 92.79 | 36.64 |
| osa/osa-postgres-0 | 9.54 | 84.72 |
| nexus/osa-ingress-nginx-6c5c7ffbbc-9jjzk | 0 | 19.69 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 3.03 | 2128.36 |
