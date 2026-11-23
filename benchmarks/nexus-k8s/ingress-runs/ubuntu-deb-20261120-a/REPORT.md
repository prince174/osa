# OCI ingress run ubuntu-deb-20261120-a

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

SHA-256 verified bytes: 60144582; HTTP requests: 6.

p95: 17512.951 ms; download time: 17.762 s.

Reconciliation: {"missing": 0, "missing_successful": 0, "mismatched_ids": 0, "duplicates": 0, "pending": 0, "wrong_digest": 0, "missing_states": 0}.

PASS: True. Digest results are reused; this is not a million Trivy executions.

## Measured resource peaks

| Pod | CPU mcores | RAM MiB |
|---|---:|---:|
| osa/osa-maven-worker-7f9685c9b9-sj8p2 | 115.57 | 35.91 |
| osa/osa-postgres-0 | 66.25 | 339.63 |
| osa/osa-proxy-6897dbc987-bxrzf | 460.62 | 40.41 |
| osa/osa-image-worker-b9468cc6b-bddsc | 247.54 | 76.12 |
| osa/osa-trivy-updater-85c847c684-vdvlt | 110.99 | 35.12 |
| osa/cross-osa-nginx-76598b6445-pljp8 | 25.84 | 11.2 |
| nexus/benchmark-nexus-b4ffd89dc-frdmh | 54.98 | 3160.43 |
| nexus/osa-ingress-nginx-5b799c4bf-tj4j6 | 28.05 | 21.85 |
| osa/osa-load-ubuntu-deb-20261120-a | 31.64 | 26.75 |
