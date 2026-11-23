# OCI ingress run million-20261119-b

Attempts: 1000000; successful complete OCI pulls: 1000000; concurrency: 128.

SHA-256 verified bytes: 4015000000; HTTP requests: 3000000.

p95: 259.708 ms; download time: 1147.644 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/cross-osa-nginx-7c6cf876f6-x5n7q | 222.15 | 26.23 |
| osa/osa-proxy-65ff6cf787-zxvvc | 684.67 | 256.88 |
| osa/osa-postgres-0 | 913.82 | 721.55 |
| osa/osa-maven-worker-7749746874-hm2kg | 100.34 | 43.2 |
| osa/osa-trivy-updater-5d94697577-95pct | 97.29 | 39.88 |
| osa/osa-image-worker-5894756979-whvhj | 91.56 | 50.57 |
| nexus/osa-ingress-nginx-65bc75786d-wtk4j | 678.51 | 39.77 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 4126.35 | 2351.0 |
| osa/osa-load-million-20261119-b | 908.95 | 55.18 |
