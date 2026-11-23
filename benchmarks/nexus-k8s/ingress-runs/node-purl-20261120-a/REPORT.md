# OCI ingress run node-purl-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 95722792; HTTP requests: 12.

p95: 40658.969 ms; download time: 41.051 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-postgres-0 | 26.62 | 656.5 |
| osa/osa-trivy-updater-66ccdcfbdf-hjxqw | 97.72 | 43.5 |
| osa/osa-maven-worker-5d985d7d8b-4jmjw | 106.22 | 43.1 |
| osa/osa-proxy-7c96d969f6-7fcld | 429.86 | 52.72 |
| osa/osa-image-worker-69786f465c-4mbbx | 303.1 | 103.88 |
| osa/cross-osa-nginx-6b5454d5c6-7txjf | 25.29 | 16.42 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 56.56 | 2814.03 |
| nexus/osa-ingress-nginx-5c594cd448-mpc5w | 18.35 | 25.85 |
| osa/osa-load-node-purl-20261120-a | 27.55 | 33.97 |
