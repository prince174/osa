# JVM origin validation — 23 ноября 2026

Prototype validate_target теперь требует непустой hostname и проверяет port через URL parser, запрещая port=0. Ранее http://:80 и некорректные порты могли дойти до I/O или очереди вместо немедленного отказа.

Проверены 7 некорректных origins и 4 допустимых (HTTP/HTTPS, нестандартный порт, IPv6), без сети. Lease/workflow-регрессия на собственной PostgreSQL прошла отдельно (jvm-origin-lease-compat-20261123/result.json). Рабочий v32, корпоративный Nexus и GUI не менялись. Это синтаксическая проверка доверенной конфигурации, не SSRF allowlist.
