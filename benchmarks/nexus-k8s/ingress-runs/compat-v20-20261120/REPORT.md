# OCI ingress run compat-v20-20261120

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

SHA-256 verified bytes: 8030; HTTP requests: 6.

p95: 16.975 ms; download time: 0.020 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-5bf87894f4-jks8h | 95.22 | 37.54 |
| osa/osa-postgres-0 | 70.49 | 550.5 |
| osa/cross-osa-nginx-7d78f848d7-x694f | 0.23 | 11.55 |
| osa/osa-proxy-5c68456f84-dl4bp | 247.01 | 42.33 |
| osa/osa-image-worker-65bfdbfb45-bnzr2 | 96.44 | 36.88 |
| osa/osa-trivy-updater-c9d45bf57-ms62r | 39.94 | 36.71 |
| nexus/osa-ingress-nginx-7ff8ff87f5-s7l5w | 3.12 | 22.28 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 5.51 | 2719.45 |
