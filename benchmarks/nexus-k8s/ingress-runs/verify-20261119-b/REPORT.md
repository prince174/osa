# OCI ingress run verify-20261119-b

Attempts: 20000; successful complete OCI pulls: 20000; concurrency: 128.

SHA-256 verified bytes: 80300000; HTTP requests: 60000.

p95: 235.232 ms; download time: 21.809 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-5894756979-whvhj | 183.6 | 72.84 |
| osa/osa-postgres-0 | 801.35 | 611.28 |
| osa/osa-trivy-updater-5d94697577-95pct | 98.76 | 35.87 |
| osa/osa-proxy-65ff6cf787-zxvvc | 571.97 | 76.2 |
| osa/cross-osa-nginx-697dbfd5cf-79dkk | 150.65 | 18.43 |
| osa/osa-maven-worker-7749746874-hm2kg | 96.99 | 39.12 |
| nexus/osa-ingress-nginx-97cb7ff6c-7smnp | 510.25 | 33.42 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 3919.79 | 2348.12 |
| osa/osa-load-verify-20261119-b | 730.42 | 31.43 |
