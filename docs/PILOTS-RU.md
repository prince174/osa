# Пилоты и нагрузочные испытания OSA Proxy

Сводка 23 ноября 2026. Доказательства ниже — сохранённые результаты конкретных прогонов, не новое тестирование сегодня. Корпоративный Nexus не использовался. Пилотный режим — наблюдение. Последний проверенный рабочий релиз v32; отдельный JVM-прототип не включён в его штатный worker/GUI.

## Нагрузочные результаты

| Прогон | Полных OCI загрузок | Максимум одновременно | p95, мс | Весь прогон, с | Проверка |
|---|---:|---:|---:|---:|---|
| [million-20261120-c](../benchmarks/nexus-k8s/ingress-runs/million-20261120-c/result.json) | 1000000 | 128 | 260.985 | 2114.071 | PASS |
| [repository-load-20261121-a](../benchmarks/nexus-k8s/ingress-runs/repository-load-20261121-a/result.json) | 10000 | 48 | 91.885 | 29.592 | PASS |
| [digest-final-20261121-a](../benchmarks/nexus-k8s/ingress-runs/digest-final-20261121-a/result.json) | 1000 | 128 | 243.038 | 11.305 | PASS |

Это загрузки одного известного digest с reuse результата, не миллион Trivy-анализов и не миллион открытых соединений. Миллионный прогон: 3 млн HTTP-запросов, 4,015 ГБ проверенных байт; сверка UUID/состояний не выявила потерь и дублей. Показатели относятся к конкретному стенду и не являются production SLO. CPU/RAM собирались дискретно, между замерами возможны пропущенные пики; подробные resources.jsonl находятся рядом с отчётами.

## Итоги пилотов

- Интеграция: CI → входной Nginx → тестовый Nexus в отдельном kind-кластере; регистрация до кэша Nexus, WAL → PostgreSQL.
- Maven/Gradle, npm и OCI: загрузки, координаты, регистрация и отчёты. Расширенные пилоты PyPI/Go/RubyGems/NuGet/Cargo/Composer перечислены в каталоге. Пределы каждого формата указаны в исходном отчёте; нельзя считать их одинаковым уровнем полноты.
- OCI: digest-кэш, постоянная БД Trivy, reuse/expiry, отдельная история результатов и политик. Реальные анализы новых digest отдельно от нагрузочных повторных загрузок.
- Отказы: тесты собственных PostgreSQL и worker-контейнеров, WAL, потерянного ACK, fencing и восстановления. Synthetic fault tests не равны реальным загрузкам.
- JVM nested prototype: реальный WAR через тестовый Nexus → отдельный parser/PG/OSV/viewer; 67 PURL, 16 находок, 12 JAR без координат, итог partial. Это отдельный анализатор, не штатный v32.
- Ограничения: причина прежнего cold repository HTTP504 окончательно не доказана; GUI timeout одного прогона не объяснён; production migration, общий worker wiring, job/history retention и нагрузка nested JVM-пути не закрыты.

## Полный каталог сохранённых приёмок

Каталог включает успешные, диагностические и отрицательные сценарии. Наличие отчёта не означает PASS: проверяйте результат/ограничения по ссылке. Каталоги без отчёта не выданы за завершённые пилоты.

- [almalinux-rpm-20261120-a: AlmaLinux / RPM внутри OCI — приёмка на v27](../benchmarks/nexus-k8s/ingress-runs/almalinux-rpm-20261120-a/REPORT-RU.md)
- [android-aar-20261121-a: Android AAR: сквозная приёмка Maven-маршрута](../benchmarks/nexus-k8s/ingress-runs/android-aar-20261121-a/REPORT-RU.md)
- [cargo-20261120-a: Cargo / crates.io — сквозная приёмка v23, 20.11.2026](../benchmarks/nexus-k8s/ingress-runs/cargo-20261120-a/REPORT-RU.md)
- [compat-android-aar: OCI ingress run compat-android-aar](../benchmarks/nexus-k8s/ingress-runs/compat-android-aar/REPORT.md)
- [compat-composer-import-20261121: OCI ingress run compat-composer-import-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-composer-import-20261121/REPORT.md)
- [compat-composer-index-20261121: OCI ingress run compat-composer-index-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-composer-index-20261121/REPORT.md)
- [compat-composer-links: OCI ingress run compat-composer-links](../benchmarks/nexus-k8s/ingress-runs/compat-composer-links/REPORT.md)
- [compat-composer-normalization: OCI ingress run compat-composer-normalization](../benchmarks/nexus-k8s/ingress-runs/compat-composer-normalization/REPORT.md)
- [compat-composer-transitive: OCI ingress run compat-composer-transitive](../benchmarks/nexus-k8s/ingress-runs/compat-composer-transitive/REPORT.md)
- [compat-composer-versioned-20261121: OCI ingress run compat-composer-versioned-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-composer-versioned-20261121/REPORT.md)
- [compat-v13-20261120: OCI ingress run compat-v13-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v13-20261120/REPORT.md)
- [compat-v14-20261120: OCI ingress run compat-v14-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v14-20261120/REPORT.md)
- [compat-v15-20261120: OCI ingress run compat-v15-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v15-20261120/REPORT.md)
- [compat-v16-20261120: OCI ingress run compat-v16-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v16-20261120/REPORT.md)
- [compat-v17-20261120: OCI ingress run compat-v17-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v17-20261120/REPORT.md)
- [compat-v18-20261120: OCI ingress run compat-v18-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v18-20261120/REPORT.md)
- [compat-v19-20261120: OCI ingress run compat-v19-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v19-20261120/REPORT.md)
- [compat-v20-20261120: OCI ingress run compat-v20-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v20-20261120/REPORT.md)
- [compat-v21-20261120: OCI ingress run compat-v21-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v21-20261120/REPORT.md)
- [compat-v22-20261120: OCI ingress run compat-v22-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v22-20261120/REPORT.md)
- [compat-v23-20261120: OCI ingress run compat-v23-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v23-20261120/REPORT.md)
- [compat-v24-20261120: OCI ingress run compat-v24-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v24-20261120/REPORT.md)
- [compat-v26-20261120: OCI ingress run compat-v26-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v26-20261120/REPORT.md)
- [compat-v29-20261120: OCI ingress run compat-v29-20261120](../benchmarks/nexus-k8s/ingress-runs/compat-v29-20261120/REPORT.md)
- [compat-v30-20261121: OCI ingress run compat-v30-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-v30-20261121/REPORT.md)
- [compat-v31-20261121: OCI ingress run compat-v31-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-v31-20261121/REPORT.md)
- [compat-v31r3-20261121: OCI ingress run compat-v31r3-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-v31r3-20261121/REPORT.md)
- [compat-v32-20261121: OCI ingress run compat-v32-20261121](../benchmarks/nexus-k8s/ingress-runs/compat-v32-20261121/REPORT.md)
- [composer-deploy-preflight-20261121-a: Composer: проверка каталога до развёртывания](../benchmarks/nexus-k8s/ingress-runs/composer-deploy-preflight-20261121-a/REPORT-RU.md)
- [composer-dist-20261120-a: Composer approved dist — пилот v29](../benchmarks/nexus-k8s/ingress-runs/composer-dist-20261120-a/REPORT-RU.md)
- [composer-import-20261121-a: Явный импорт Composer-метаданных — 21 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/composer-import-20261121-a/REPORT-RU.md)
- [composer-index-20261121-a: Статический Composer repository через Nexus — download-only пилот](../benchmarks/nexus-k8s/ingress-runs/composer-index-20261121-a/REPORT-RU.md)
- [composer-links-20261121-a: Composer: сохранение dependency links и реальный virtual provider](../benchmarks/nexus-k8s/ingress-runs/composer-links-20261121-a/REPORT-RU.md)
- [composer-normalization-20261121-a: Composer: исключение непроверенного version_normalized](../benchmarks/nexus-k8s/ingress-runs/composer-normalization-20261121-a/REPORT-RU.md)
- [composer-oci-20261120-a: PHP/Composer внутри реального OCI — 20.11.2026](../benchmarks/nexus-k8s/ingress-runs/composer-oci-20261120-a/REPORT-RU.md)
- [composer-pagination-20261121-b: Просмотр Composer-попыток старше 100 записей — v31-r3](../benchmarks/nexus-k8s/ingress-runs/composer-pagination-20261121-b/REPORT-RU.md)
- [composer-transitive-20261121-a: Composer: реальная транзитивная зависимость через Nexus](../benchmarks/nexus-k8s/ingress-runs/composer-transitive-20261121-a/REPORT-RU.md)
- [composer-unmapped-20261121-a: Composer без привязки: сквозная приёмка v30](../benchmarks/nexus-k8s/ingress-runs/composer-unmapped-20261121-a/REPORT-RU.md)
- [composer-unmapped-local-v30: Composer без привязки: локальный кандидат v30](../benchmarks/nexus-k8s/ingress-runs/composer-unmapped-local-v30/REPORT-RU.md)
- [composer-versioned-20261121-a: Composer: неизменяемая публикация metadata snapshot](../benchmarks/nexus-k8s/ingress-runs/composer-versioned-20261121-a/REPORT-RU.md)
- [digest-control-20261120-d: Проверка хранения результатов по digest — 20.11.2026](../benchmarks/nexus-k8s/ingress-runs/digest-control-20261120-d/ACCEPTANCE-RU.md)
- [digest-control-20261121-a: Контроль хранения по digest — 21 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/digest-control-20261121-a/REPORT-RU.md)
- [digest-final-20261121-a: Хранение результатов образов по digest: контроль 21 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/digest-final-20261121-a/REPORT-RU.md)
- [digest-verify-20261120-b: OCI ingress run digest-verify-20261120-b](../benchmarks/nexus-k8s/ingress-runs/digest-verify-20261120-b/REPORT.md)
- [gem-20261120-a: Universal RubyGems .gem — v17](../benchmarks/nexus-k8s/ingress-runs/gem-20261120-a/REPORT-RU.md)
- [go-module-20261120-a: Standalone Go modules — v16](../benchmarks/nexus-k8s/ingress-runs/go-module-20261120-a/REPORT-RU.md)
- [go-purl-20261120-a: Go-binary внутри OCI: приёмка и кратность находок](../benchmarks/nexus-k8s/ingress-runs/go-purl-20261120-a/REPORT-RU.md)
- [go-targets-20261120-a: Trivy Target и кратность: приёмка v11](../benchmarks/nexus-k8s/ingress-runs/go-targets-20261120-a/REPORT-RU.md)
- [java-war-20261121-a: Приёмка Java WAR через Nginx/Nexus — 21 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/java-war-20261121-a/REPORT-RU.md)
- [jvm-corruption-20261121-a: Исправление отказа JVM-прототипа на повреждённом DEFLATE](../benchmarks/nexus-k8s/ingress-runs/jvm-corruption-20261121-a/REPORT-RU.md)
- [jvm-cursor-shape-20261123-a: Строгая форма quarantine cursor — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-cursor-shape-20261123-a/REPORT-RU.md)
- [jvm-feeds-20261121-b: JVM-прототип: OSV/OpenSSF для подтверждённых вложенных координат](../benchmarks/nexus-k8s/ingress-runs/jvm-feeds-20261121-b/REPORT-RU.md)
- [jvm-leases-20261121-a: JVM-прототип: PostgreSQL очередь, lease и атомарное fencing](../benchmarks/nexus-k8s/ingress-runs/jvm-leases-20261121-a/REPORT-RU.md)
- [jvm-limit-config-20261123-a: Проверка конфигурации JVM limits — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-limit-config-20261123-a/REPORT-RU.md)
- [jvm-limit-container-20261123-a: Контейнерная проверка JVM limits — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-limit-container-20261123-a/REPORT-RU.md)
- [jvm-linked-nexus-20261121-b: JVM-прототип: связь ingress UUID со снимком сохранена в PostgreSQL](../benchmarks/nexus-k8s/ingress-runs/jvm-linked-nexus-20261121-b/REPORT-RU.md)
- [jvm-nexus-gui-20261121-a: JVM: сквозная приёмка через тестовый Nginx/Nexus и отдельный viewer](../benchmarks/nexus-k8s/ingress-runs/jvm-nexus-gui-20261121-a/REPORT-RU.md)
- [jvm-origin-validation-20261123-a: JVM origin validation — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-origin-validation-20261123-a/REPORT-RU.md)
- [jvm-pg-outage-20261121-a: JVM-прототип: полная остановка своей PostgreSQL и восстановление WAL/jobs](../benchmarks/nexus-k8s/ingress-runs/jvm-pg-outage-20261121-a/REPORT-RU.md)
- [jvm-pipeline-20261121-b: JVM-прототип: загрузка по digest → разбор → PostgreSQL](../benchmarks/nexus-k8s/ingress-runs/jvm-pipeline-20261121-b/REPORT-RU.md)
- [jvm-poison-fixed-20261121-b: JVM-прототип: повреждённое задание больше не блокирует очередь](../benchmarks/nexus-k8s/ingress-runs/jvm-poison-fixed-20261121-b/REPORT-RU.md)
- [jvm-preclaim-outage-20261123-a: JVM runtime: отказ БД до claim — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-preclaim-outage-20261123-a/REPORT-RU.md)
- [jvm-process-20261121-a: JVM-прототип: прерываемый процесс разбора](../benchmarks/nexus-k8s/ingress-runs/jvm-process-20261121-a/REPORT-RU.md)
- [jvm-quarantine-ack-20261122-b: JVM-прототип: учёт WAL ACK перед будущей ротацией quarantine](../benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-ack-20261122-b/REPORT-RU.md)
- [jvm-quarantine-purge-20261122-b: JVM-прототип: ограниченная очистка quarantine payload с tombstones](../benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-purge-20261122-b/REPORT-RU.md)
- [jvm-quarantine-review-20261122-b: JVM-прототип: read-only операторский API quarantine](../benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-review-20261122-b/REPORT-RU.md)
- [jvm-real-restart-20261121-a: JVM-прототип: реальный kill/restart worker и автоматическое продление lease](../benchmarks/nexus-k8s/ingress-runs/jvm-real-restart-20261121-a/REPORT-RU.md)
- [jvm-renew-monotonic-20261123-a: Монотонное продление lease — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-renew-monotonic-20261123-a/REPORT-RU.md)
- [jvm-report-api-20261121-b: JVM-прототип: защищённый read-only API снимков](../benchmarks/nexus-k8s/ingress-runs/jvm-report-api-20261121-b/REPORT-RU.md)
- [jvm-restart-regression-20261123-a: Повторяемая container restart-регрессия — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-restart-regression-20261123-a/REPORT-RU.md)
- [jvm-retention-20261121-b: JVM-прототип: ограниченная ротация снимков и инвентаря](../benchmarks/nexus-k8s/ingress-runs/jvm-retention-20261121-b/REPORT-RU.md)
- [jvm-snapshots-20261121-b: JVM-прототип: неизменяемые снимки оценок фидов в PostgreSQL](../benchmarks/nexus-k8s/ingress-runs/jvm-snapshots-20261121-b/REPORT-RU.md)
- [jvm-store-20261121-b: Локальное хранение JVM-инвентаря по digest и версии парсера](../benchmarks/nexus-k8s/ingress-runs/jvm-store-20261121-b/REPORT-RU.md)
- [jvm-viewer-20261121-a: JVM-прототип: отдельный GUI исторического отчёта](../benchmarks/nexus-k8s/ingress-runs/jvm-viewer-20261121-a/REPORT-RU.md)
- [jvm-wal-cache-20261121-b: JVM-прототип: доверенный ingress receipt на cache hit и восстановление WAL](../benchmarks/nexus-k8s/ingress-runs/jvm-wal-cache-20261121-b/REPORT-RU.md)
- [jvm-wal-quarantine-20261121-a: JVM-прототип: durable quarantine некорректных WAL-envelopes](../benchmarks/nexus-k8s/ingress-runs/jvm-wal-quarantine-20261121-a/REPORT-RU.md)
- [jvm-war-inventory-20261121-a: Локальный прототип инвентаризации вложенных JVM-архивов](../benchmarks/nexus-k8s/ingress-runs/jvm-war-inventory-20261121-a/REPORT-RU.md)
- [jvm-worker-config-20261123-a: Worker config validation — 23 ноября 2026](../benchmarks/nexus-k8s/ingress-runs/jvm-worker-config-20261123-a/REPORT-RU.md)
- [jvm-workflow-20261121-a: JVM-прототип: единый request workflow от загрузки до снимка оценки](../benchmarks/nexus-k8s/ingress-runs/jvm-workflow-20261121-a/REPORT-RU.md)
- [mal-occurrences-v26: Все вхождения MAL-компонента внутри OCI — v26](../benchmarks/nexus-k8s/ingress-runs/mal-occurrences-v26/REPORT-RU.md)
- [maven-oci-20261120-a: Java/Maven JAR внутри OCI — 20.11.2026](../benchmarks/nexus-k8s/ingress-runs/maven-oci-20261120-a/REPORT-RU.md)
- [maven-paths-20261120-a: Файлы компонентов и находок Trivy — v25](../benchmarks/nexus-k8s/ingress-runs/maven-paths-20261120-a/REPORT-RU.md)
- [million-20261119-a: OCI ingress run million-20261119-a](../benchmarks/nexus-k8s/ingress-runs/million-20261119-a/REPORT.md)
- [million-20261119-b: Повторный миллионный прогон — приёмка](../benchmarks/nexus-k8s/ingress-runs/million-20261119-b/REPORT-RU.md)
- [million-20261120-c: Повторный миллионный OCI-тест — v13](../benchmarks/nexus-k8s/ingress-runs/million-20261120-c/REPORT-RU.md)
- [node-purl-20261120-a: Node.js/npm внутри OCI — сквозная приёмка](../benchmarks/nexus-k8s/ingress-runs/node-purl-20261120-a/REPORT-RU.md)
- [nuget-20261120-a: NuGet V3 .nupkg — v19](../benchmarks/nexus-k8s/ingress-runs/nuget-20261120-a/REPORT-RU.md)
- [nuget-v2-20261120-a: NuGet V2 через Nexus — v22](../benchmarks/nexus-k8s/ingress-runs/nuget-v2-20261120-a/REPORT-RU.md)
- [package-freshness-v24: Актуальность пакетного OSV-кэша — v24, 20.11.2026](../benchmarks/nexus-k8s/ingress-runs/package-freshness-v24/REPORT-RU.md)
- [pilot-20261119-a: OCI ingress run pilot-20261119-a](../benchmarks/nexus-k8s/ingress-runs/pilot-20261119-a/REPORT.md)
- [projection-migration-wal-20261121-a: Проекция: writer lock, SQLite WAL и откат — отдельная БД](../benchmarks/nexus-k8s/ingress-runs/projection-migration-wal-20261121-a/REPORT-RU.md)
- [projection-readiness-20261121-a: Readiness проекции: атомарная публикация и параллельная установка](../benchmarks/nexus-k8s/ingress-runs/projection-readiness-20261121-a/REPORT-RU.md)
- [projection-writecost-20261121-a: Проекция events: цена INSERT и фазового UPDATE — локальный тест](../benchmarks/nexus-k8s/ingress-runs/projection-writecost-20261121-a/REPORT-RU.md)
- [pypi-20261120-a: PyPI wheel / sdist: сквозная приёмка v13](../benchmarks/nexus-k8s/ingress-runs/pypi-20261120-a/REPORT-RU.md)
- [python-purl-20261120-a: Python-компоненты в OCI: сквозная приёмка](../benchmarks/nexus-k8s/ingress-runs/python-purl-20261120-a/REPORT-RU.md)
- [repository-load-20261121-a: Репозитории под нагрузкой: 10 000 OCI-загрузок на v32](../benchmarks/nexus-k8s/ingress-runs/repository-load-20261121-a/REPORT-RU.md)
- [repository-profile-io-20261121-a: Точное агрегирование репозиториев: read-only профиль](../benchmarks/nexus-k8s/ingress-runs/repository-profile-io-20261121-a/REPORT-RU.md)
- [repository-projection-20261121-a: Узкая проекция events: локальный прототип, не развёрнут](../benchmarks/nexus-k8s/ingress-runs/repository-projection-20261121-a/REPORT-RU.md)
- [repository-resilience-20261121-a: Репозитории: бюджет чтения, кэш и обработка таймаута — v32](../benchmarks/nexus-k8s/ingress-runs/repository-resilience-20261121-a/REPORT-RU.md)
- [rpm-evr-20261120-a: RPM Release/Epoch и точные версии — v28](../benchmarks/nexus-k8s/ingress-runs/rpm-evr-20261120-a/REPORT-RU.md)
- [ruby-purl-20261120-a: RubyGems внутри OCI: сквозная приёмка](../benchmarks/nexus-k8s/ingress-runs/ruby-purl-20261120-a/REPORT-RU.md)
- [ubuntu-deb-20261120-a: Применимость OSV MAL и Ubuntu DEB внутри OCI — v27](../benchmarks/nexus-k8s/ingress-runs/ubuntu-deb-20261120-a/REPORT-RU.md)
- [verify-20261119-b: OCI ingress run verify-20261119-b](../benchmarks/nexus-k8s/ingress-runs/verify-20261119-b/REPORT.md)
- [warm-20261119-a: OCI ingress run warm-20261119-a](../benchmarks/nexus-k8s/ingress-runs/warm-20261119-a/REPORT.md)
