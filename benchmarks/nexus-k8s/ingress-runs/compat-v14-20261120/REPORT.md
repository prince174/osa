# OCI ingress run compat-v14-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 341.645 ms; download time: 0.346 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-5556cf5f9b-qh2mf | 47.7 | 36.19 |
| osa/osa-proxy-8d686dd57-7rm4r | 105.01 | 42.96 |
| osa/osa-postgres-0 | 93.21 | 463.57 |
| osa/osa-trivy-updater-7548c7d9cd-x4mhd | 25.97 | 34.62 |
| osa/osa-maven-worker-6f98b8cd87-vhzmq | 54.65 | 38.66 |
| osa/cross-osa-nginx-6c547479f7-x8wdr | 0.59 | 14.82 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 4.94 | 2073.23 |
| nexus/osa-ingress-nginx-67764f76bb-lvsgg | 2.18 | 25.23 |
