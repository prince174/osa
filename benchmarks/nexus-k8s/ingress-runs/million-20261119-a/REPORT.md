# OCI ingress run million-20261119-a

Attempts: 1000000; successful complete OCI pulls: 938451; concurrency: 128.

SHA-256 verified bytes: 3767880765; HTTP requests: 2876902.

p95: 1244.886 ms; download time: 3627.362 s.

Reconciliation: {"missing": 61549, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: False. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 1098.36 | 860.8 |
| osa/osa-trivy-updater-9d7bc7976-r9whn | 118.33 | 39.94 |
| osa/osa-maven-worker-5b6f645949-vrsk6 | 122.93 | 43.81 |
| osa/osa-image-worker-7b6b6b84c6-gflts | 123.08 | 43.34 |
| osa/cross-osa-nginx-76f5c99c8b-9s7cj | 9741.35 | 36.51 |
| osa/osa-proxy-6c7f6ff5cb-mdvql | 1023.03 | 107.3 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 3217.09 | 2137.29 |
| nexus/osa-ingress-nginx-6c5c7ffbbc-9jjzk | 1555.62 | 28.25 |
| osa/osa-load-million-20261119-a | 745.79 | 52.62 |
