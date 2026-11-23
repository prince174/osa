# OCI ingress run compat-v15-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 30.735 ms; download time: 0.035 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-image-worker-69786f465c-4mbbx | 108.95 | 36.44 |
| osa/cross-osa-nginx-6b5454d5c6-7txjf | 0.32 | 11.0 |
| osa/osa-trivy-updater-66ccdcfbdf-hjxqw | 109.43 | 36.44 |
| osa/osa-maven-worker-5d985d7d8b-4jmjw | 105.34 | 36.73 |
| osa/osa-postgres-0 | 33.07 | 734.29 |
| osa/osa-proxy-7c96d969f6-7fcld | 359.23 | 42.91 |
| nexus/osa-ingress-nginx-5c594cd448-mpc5w | 2.34 | 21.96 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 7.47 | 2056.3 |
