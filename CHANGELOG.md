# Changelog Anub'arak

## 2026-11-23 — test: gate availability isolation and parser checks in CI

Добавлены воспроизводимый no-network runner и CI steps static/parser/PostgreSQL/Nginx-fault. Сохранён открытый SLA-блокер strict auth_request и upstream cold-miss; main production config не заменён.

## 2026-11-23 — первоначальная фиксация текущей версии

Импорт Anub'arak v32 и экспериментального JVM-пути, схем, исторических доказательств, 21 PG + 4 изолированных проверок и CI runner. SLA-аудит выявил fail-closed зависимость auth_request; добавлены отдельный availability-first draft, fault tests и открытый чек-лист. Это фиксация состояния, не утверждение готовности к production.

До первоначального импорта 23 ноября 2026 каталог G:/code/osa не был Git-репозиторием. Поэтому список всех коммитов, их hashes, авторов и дат достоверно восстановить невозможно. Ниже — каталог изменений/проверок по сохранённым отчётам, **не вымышленные Git-коммиты**. Для настоящего commit changelog требуется исходная Git-история.

Рабочий релиз v32 и отдельные prototype-изменения разграничены в исходных отчётах. Отсутствие записи в каталоге не доказывает отсутствие изменения: каталог покрывает только сохранённые отчёты.

## warm-20261119-a

[OCI ingress run warm-20261119-a](benchmarks/nexus-k8s/ingress-runs/warm-20261119-a/REPORT.md)

Attempts: 5000; successful complete OCI pulls: 5000; concurrency: 128.

## verify-20261119-b

[OCI ingress run verify-20261119-b](benchmarks/nexus-k8s/ingress-runs/verify-20261119-b/REPORT.md)

Attempts: 20000; successful complete OCI pulls: 20000; concurrency: 128.

## ubuntu-deb-20261120-a

[Применимость OSV MAL и Ubuntu DEB внутри OCI — v27](benchmarks/nexus-k8s/ingress-runs/ubuntu-deb-20261120-a/REPORT-RU.md)

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS** на двух локальных Kubernetes-кластерах в режиме наблюдения. Корпоративный контур не изменялся.

## ruby-purl-20261120-a

[RubyGems внутри OCI: сквозная приёмка](benchmarks/nexus-k8s/ingress-runs/ruby-purl-20261120-a/REPORT-RU.md)

На неизменённой v10 проверен linux/amd64 `ruby:3.3-alpine`, зафиксированный в digest `sha256:3b0927580e2d2ec4587172965b2f274f018b7188ea2a8c7a90611aa601bc4fcd`.

## rpm-evr-20261120-a

[RPM Release/Epoch и точные версии — v28](benchmarks/nexus-k8s/ingress-runs/rpm-evr-20261120-a/REPORT-RU.md)

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS** на двух локальных Kubernetes-кластерах, режим наблюдения. Корпоративный контур не изменялся.

## repository-resilience-20261121-a

[Репозитории: бюджет чтения, кэш и обработка таймаута — v32](benchmarks/nexus-k8s/ingress-runs/repository-resilience-20261121-a/REPORT-RU.md)

После ранее зафиксированного первого HTTP 504 проверена конфигурация: общий asyncpg command_timeout равен 15 с, а список репозиториев агрегирует миллионы events. Историческая запись service_logs содержит только «Error handling request», без traceback, поэтому **точная причина того 504 не установлена**. Не выдаём увеличение бюджета за доказанное устранение I/O/планировочной проблемы.

## repository-projection-20261121-a

[Узкая проекция events: локальный прототип, не развёрнут](benchmarks/nexus-k8s/ingress-runs/repository-projection-20261121-a/REPORT-RU.md)

Для снижения объёма чтения точных счётчиков подготовлена экспериментальная SQL-проекция. Она хранит по одной узкой записи на event: id, repository, scan_id, date и два признака пути, вычисляемые из reference. Statement-level triggers поддерживают INSERT, DELETE, релевантный UPDATE и TRUNCATE в той же PostgreSQL-транзакции. Длинный reference и поля состояния повторно не сканируются при агрегировании.

## repository-profile-io-20261121-a

[Точное агрегирование репозиториев: read-only профиль](benchmarks/nexus-k8s/ingress-runs/repository-profile-io-20261121-a/REPORT-RU.md)

Добавлен `repository-query-profile.py --run RUN [--io-timing]`. Он извлекает SQL из работающего Anub'arak, выполняет два `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` в read-only транзакции, сохраняет план, параметры PostgreSQL, статистику events и дискретные CPU/RAM samples. На каждый SELECT установлен session-local statement_timeout 45 с; tool допускается только для kind-osa-cross. Никакие индексы, прикладные строки, VACUUM/ANALYZE таблицы или постоянные параметры не меняются.

## repository-load-20261121-a

[Репозитории под нагрузкой: 10 000 OCI-загрузок на v32](benchmarks/nexus-k8s/ingress-runs/repository-load-20261121-a/REPORT-RU.md)

Добавлен повторяемый `repository-load-monitor.py --run RUN`: три чтения API репозиториев с паузами после ответа, измерение времени, counts_as_of, прогресса загрузочного прогона и количества событий до/после чтения. Для свежего среза проверяются границы фактически наблюдавшегося append-only набора; для кэша сохраняется тот же JSON и его прежний counts_as_of. Ошибка или отсутствие пересечения с доставкой событий не выдаются за успешную нагрузочную приёмку.

## python-purl-20261120-a

[Python-компоненты в OCI: сквозная приёмка](benchmarks/nexus-k8s/ingress-runs/python-purl-20261120-a/REPORT-RU.md)

На работающей v10 без изменения приложения. linux/amd64 python:3.13-alpine разрешён в digest `sha256:d76f585fb0d5107dd47143da5e61554fd9cae656a30f3470f815cb8475769b6a` и все загрузки выполнялись по digest через входной Nginx и тестовый Nexus в другом kind-кластере.

## pypi-20261120-a

[PyPI wheel / sdist: сквозная приёмка v13](benchmarks/nexus-k8s/ingress-runs/pypi-20261120-a/REPORT-RU.md)

Развёрнут `osa-proxy:ingress-digest-v13`, manifest list `sha256:f0510d347254cc997ff99661d89dc43b3ac37d0411cd2e4e911a10dfcd427273`.

## projection-writecost-20261121-a

[Проекция events: цена INSERT и фазового UPDATE — локальный тест](benchmarks/nexus-k8s/ingress-runs/projection-writecost-20261121-a/REPORT-RU.md)

Добавлен повторяемый benchmark следующего gate перед возможным внедрением проекции. Он работает только с PostgreSQL localhost отдельного Docker namespace. Использована схема из образа v32 и экспериментальные триггеры; Kubernetes, Nexus, сканеры и реальные компоненты не задействованы. **Проекция остаётся неразвёрнутым прототипом.**

## projection-readiness-20261121-a

[Readiness проекции: атомарная публикация и параллельная установка](benchmarks/nexus-k8s/ingress-runs/projection-readiness-20261121-a/REPORT-RU.md)

Добавлен экспериментальный installer/readiness helper. Он пока **не импортируется работающим Anub'arak, schema.sql или Dockerfile**. Проверка выполнена только в отдельной PostgreSQL с 2000 синтетических events, без Nginx/Nexus/скачиваний/сканеров. Тест, результат, среда и cleanup.

## projection-migration-wal-20261121-a

[Проекция: writer lock, SQLite WAL и откат — отдельная БД](benchmarks/nexus-k8s/ingress-runs/projection-migration-wal-20261121-a/REPORT-RU.md)

Добавлен повторяемый тест следующего migration gate для узкой проекции. Используются текущие `osa.admin_app`, `durable_spool.BatchWriter`, два настоящих `ingress.record` и PostgreSQL 17 в отдельном временном контейнере. Подключение жёстко направлено на localhost внутри namespace этого контейнера; Kubernetes и корпоративный Nexus не используются.

## pilot-20261119-a

[OCI ingress run pilot-20261119-a](benchmarks/nexus-k8s/ingress-runs/pilot-20261119-a/REPORT.md)

Attempts: 1000; successful complete OCI pulls: 1000; concurrency: 48.

## package-freshness-v24

[Актуальность пакетного OSV-кэша — v24, 20.11.2026](benchmarks/nexus-k8s/ingress-runs/package-freshness-v24/REPORT-RU.md)

**PASS.** Исправлен подтверждённый дефект существующих пакетных маршрутов. Новая экосистема в этом цикле не добавлялась. Корпоративный контур не изменялся; локальный Kubernetes-стенд остаётся в режиме наблюдения.

## nuget-v2-20261120-a

[NuGet V2 через Nexus — v22](benchmarks/nexus-k8s/ingress-runs/nuget-v2-20261120-a/REPORT-RU.md)

Добавлена совместимость компонентных загрузок NuGet V2 с существующим kind `nuget`, нормализацией и OSV-кэшем. На отдельном тестовом Nexus создан `osa-cross-nuget-v2`, remote `https://www.nuget.org/api/v2`, protocol V2. V3-репозиторий не перенастраивался.

## nuget-20261120-a

[NuGet V3 .nupkg — v19](benchmarks/nexus-k8s/ingress-runs/nuget-20261120-a/REPORT-RU.md)

Добавлена регистрация NuGet V3 package-content запросов перед существующим Nexus: kind `nuget`, OSV ecosystem `NuGet`, переключатель `osv_nuget`, endpoint `NUGET_OSV_ENDPOINT`, PostgreSQL-кэш и планировщик `osv-nuget`. В GUI — группа .NET и обычный отчёт/история политики.

## node-purl-20261120-a

[Node.js/npm внутри OCI — сквозная приёмка](benchmarks/nexus-k8s/ingress-runs/node-purl-20261120-a/REPORT-RU.md)

На изолированном стенде v15 подтверждено покрытие npm-компонентов внутри Docker-образа. Путь: загрузчик OCI → входной Nginx → тестовый Nexus → регистрация UUID/PostgreSQL → Trivy → OSV/OpenSSF PURL-кэш → отчёт GUI. Код сервиса и маршруты не менялись; доработана автоматическая приёмка.

## million-20261120-c

[Повторный миллионный OCI-тест — v13](benchmarks/nexus-k8s/ingress-runs/million-20261120-c/REPORT-RU.md)

Результат: **PASS**. Путь: клиент → входной Nginx → тестовый Nexus → Anub'arak WAL → PostgreSQL. Корпоративный контур не изменялся.

## million-20261119-b

[Повторный миллионный прогон — приёмка](benchmarks/nexus-k8s/ingress-runs/million-20261119-b/REPORT-RU.md)

1 000 000 / 1 000 000 полных OCI-загрузок; 128 одновременно; ошибок и дублей нет. 3 000 000 HTTP-запросов, 4,015,000,000 байт проверены SHA-256. p95: 259.708 мс. HTTP-выдача: 1147.644 с; все решения в БД: не позднее 1505.797 с по выборочным замерам.

## million-20261119-a

[OCI ingress run million-20261119-a](benchmarks/nexus-k8s/ingress-runs/million-20261119-a/REPORT.md)

Attempts: 1000000; successful complete OCI pulls: 938451; concurrency: 128.

## maven-paths-20261120-a

[Файлы компонентов и находок Trivy — v25](benchmarks/nexus-k8s/ingress-runs/maven-paths-20261120-a/REPORT-RU.md)

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS** на двух локальных Kubernetes-кластерах, режим наблюдения. Корпоративный контур не изменялся.

## maven-oci-20261120-a

[Java/Maven JAR внутри OCI — 20.11.2026](benchmarks/nexus-k8s/ingress-runs/maven-oci-20261120-a/REPORT-RU.md)

**PASS** на текущем v24, без изменения runtime-кода и rollout. Расширено проверенное покрытие Java-библиотек внутри контейнеров. Проверка не заменяет отдельный Maven/Gradle-путь загрузки пакетов. Только два локальных Kubernetes-кластера, режим наблюдения; корпоративный контур не изменялся.

## mal-occurrences-v26

[Все вхождения MAL-компонента внутри OCI — v26](benchmarks/nexus-k8s/ingress-runs/mal-occurrences-v26/REPORT-RU.md)

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS**. Исправление существующего OCI-пути, без новой экосистемы и без изменения режима наблюдения. Корпоративный контур не затрагивался.

## jvm-workflow-20261121-a

[JVM-прототип: единый request workflow от загрузки до снимка оценки](benchmarks/nexus-k8s/ingress-runs/jvm-workflow-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_request_workflow.py`, объединяющий digest-verified download → отдельный parser process → immutable inventory → per-PURL OSV cache/evaluation → immutable request snapshot. Проверка: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --workflow`.

## jvm-worker-config-20261123-a

[Worker config validation — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-worker-config-20261123-a/REPORT-RU.md)

JVM prototype runtime проверяет lease, renewal interval и backoff до обращения к pool и claim. Ранее неверный backoff мог обнаружиться лишь при обработке ошибки, оставив job processing до expiry. Теперь запрещены bool вместо чисел, NaN/Infinity и значения вне диапазонов.

## jvm-war-inventory-20261121-a

[Локальный прототип инвентаризации вложенных JVM-архивов](benchmarks/nexus-k8s/ingress-runs/jvm-war-inventory-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлены экспериментальный `prototypes/jvm_archive_inventory.py` и воспроизводимый `jvm-war-prototype-check.py --run NEW-RUN`. Это самостоятельный локальный шаг к рекурсивному анализу WAR, не новый рабочий сканер: воркеры, PostgreSQL, фиды и GUI с ним пока не связаны. На стенде остаётся v32; Dockerfile, Kubernetes и корпоративный Nexus этим шагом не менялись.

## jvm-wal-quarantine-20261121-a

[JVM-прототип: durable quarantine некорректных WAL-envelopes](benchmarks/nexus-k8s/ingress-runs/jvm-wal-quarantine-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_wal_quarantine.py` и отдельный флаг `quarantine_invalid` в экспериментальном WAL→PG intake. По умолчанию флаг выключен. Это продолжение PG poison-job isolation: теперь можно сохранить некорректный producer envelope до попытки enqueue, не теряя его и не блокируя следующий корректный job.

## jvm-wal-cache-20261121-b

[JVM-прототип: доверенный ingress receipt на cache hit и восстановление WAL](benchmarks/nexus-k8s/ingress-runs/jvm-wal-cache-20261121-b/REPORT-RU.md)

21 ноября 2026. Workflow теперь принимает внутренний `trusted_ingress` envelope (origin, path, receipt), независимо от того, скачивает ли сам анализатор архив или использует digest-cache. Это устраняет отсутствие связи нового CI-request со snapshot при reused inventory. Вход заранее нормализуется/проверяется; после await используются подготовленные неизменяемые значения. Старый UUID с другим или отсутствующим ingress evidence не переписывается.

## jvm-viewer-20261121-a

[JVM-прототип: отдельный GUI исторического отчёта](benchmarks/nexus-k8s/ingress-runs/jvm-viewer-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлен опциональный viewer для `jvm_report_api.app(..., viewer=True)` и HTML/JS/CSS в prototypes. Он не подключён к рабочему index.html или admin_app. Проверка: `python benchmarks/nexus-k8s/jvm-gui-check.py`.

## jvm-store-20261121-b

[Локальное хранение JVM-инвентаря по digest и версии парсера](benchmarks/nexus-k8s/ingress-runs/jvm-store-20261121-b/REPORT-RU.md)

21 ноября 2026. Добавлен экспериментальный `prototypes/jvm_inventory_store.py`, проверенный командой `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN` на собственной временной PostgreSQL. Модуль не входит в schema.sql, Dockerfile, воркеры, API или GUI рабочего сервиса. Стенд остаётся v32, корпоративный контур не менялся.

## jvm-snapshots-20261121-b

[JVM-прототип: неизменяемые снимки оценок фидов в PostgreSQL](benchmarks/nexus-k8s/ingress-runs/jvm-snapshots-20261121-b/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_evaluation_store.py`. Снимки оценок отделены от неизменяемого inventory и от шестичасового кэша ответов OSV. Проверка: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --snapshots` на собственной временной PostgreSQL.

## jvm-retention-20261121-b

[JVM-прототип: ограниченная ротация снимков и инвентаря](benchmarks/nexus-k8s/ingress-runs/jvm-retention-20261121-b/REPORT-RU.md)

21 ноября 2026. Добавлен экспериментальный `prototypes/jvm_retention.py`, проверенный командой `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --retention` на своей временной PostgreSQL. Рабочая схема, scheduler, GUI-настройки и OCI retention не менялись; стенд остаётся v32.

## jvm-restart-regression-20261123-a

[Повторяемая container restart-регрессия — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-restart-regression-20261123-a/REPORT-RU.md)

Restart helper получил --run с проверкой идентификатора и отказом перезаписывать существующий evidence-каталог. Это позволяет повторять проверку на текущем prototype-коде, сохраняя прежние доказательства.

## jvm-report-api-20261121-b

[JVM-прототип: защищённый read-only API снимков](benchmarks/nexus-k8s/ingress-runs/jvm-report-api-20261121-b/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_report_api.py`: GET /api/jvm/reports/{UUID} на отдельном aiohttp application. Проверено реальными HTTP-запросами к TestServer и собственной PostgreSQL: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --api`.

## jvm-renew-monotonic-20261123-a

[Монотонное продление lease — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-renew-monotonic-20261123-a/REPORT-RU.md)

JVM prototype renew использует GREATEST текущего lease_until и нового срока. Ранее вызов renewal с меньшим lease_seconds мог неожиданно сократить действующую аренду. Теперь он сохраняет больший срок, при этом истёкший/чужой token по-прежнему не продлевается.

## jvm-real-restart-20261121-a

[JVM-прототип: реальный kill/restart worker и автоматическое продление lease](benchmarks/nexus-k8s/ingress-runs/jvm-real-restart-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_worker_runtime.py`: один claim с фоновой проверкой/renew lease, отменой workflow при утрате аренды и fail/backoff после исключения. Runtime выключен по умолчанию и не зарегистрирован как роль рабочего Anub'arak v32. Для выполнения и renewal требуются отдельные соединения pool (минимум 2).

## jvm-quarantine-review-20261122-b

[JVM-прототип: read-only операторский API quarantine](benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-review-20261122-b/REPORT-RU.md)

22 ноября 2026. Добавлен опциональный `review_quarantine` у отдельного prototype API и `jvm_quarantine_review.py`. По умолчанию маршруты не подключены. Существующий Bearer middleware проверяет токен до аргументов и чтения PostgreSQL.

## jvm-quarantine-purge-20261122-b

[JVM-прототип: ограниченная очистка quarantine payload с tombstones](benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-purge-20261122-b/REPORT-RU.md)

22 ноября 2026. Добавлен `prototypes/jvm_quarantine_retention.py`. Cleaner **выключен по умолчанию**, не связан с рабочим scheduler или GUI. Удаление включалось явно только в собственной временной PostgreSQL теста.

## jvm-quarantine-ack-20261122-b

[JVM-прототип: учёт WAL ACK перед будущей ротацией quarantine](benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-ack-20261122-b/REPORT-RU.md)

22 ноября 2026 (Asia/Yekaterinburg). Добавлен nullable `wal_acked_at` и внутренний record_ack в экспериментальной PG quarantine. Intake опционально записывает этот watermark **после успешного SQLite ACK**, с проверкой payload fingerprint. По умолчанию запись watermark выключена. Неизменяемая evidence и recorded_at не переписываются.

## jvm-process-20261121-a

[JVM-прототип: прерываемый процесс разбора](benchmarks/nexus-k8s/ingress-runs/jvm-process-20261121-a/REPORT-RU.md)

21 ноября 2026. Синхронный ZIP parser вынесен из asyncio-процесса экспериментального pipeline в отдельный Python child. Добавлен `prototypes/jvm_parser_process.py`; pipeline теперь ждёт его асинхронно. Это локальная интеграция прототипа, не релиз рабочих воркеров: v32, Kubernetes, рабочая БД и корпоративный Nexus не менялись.

## jvm-preclaim-outage-20261123-a

[JVM runtime: отказ БД до claim — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-preclaim-outage-20261123-a/REPORT-RU.md)

Первоначальный acquire/claim теперь ограничен 5 секундами и обрабатывает ошибки соединения как state=deferred. Ранее этот участок находился вне error handling runtime и мог завершать вызов исключением до запуска workflow. Незавершённый claim при неопределённом исходе по-прежнему защищён lease/reclaim.

## jvm-poison-fixed-20261121-b

[JVM-прототип: повреждённое задание больше не блокирует очередь](benchmarks/nexus-k8s/ingress-runs/jvm-poison-fixed-20261121-b/REPORT-RU.md)

21 ноября 2026. До исправления на собственной PostgreSQL воспроизведён дефект: первый job с повреждённым payload дважды вызывал ValueError при claim; транзакция откатывалась, и следующее корректное задание оставалось stored. Это бесконечная блокировка на одном UUID без увеличения attempts.

## jvm-pipeline-20261121-b

[JVM-прототип: загрузка по digest → разбор → PostgreSQL](benchmarks/nexus-k8s/ingress-runs/jvm-pipeline-20261121-b/REPORT-RU.md)

21 ноября 2026. Соединены ранее проверенные локальные parser/store: новый `prototypes/jvm_inventory_pipeline.py`. Проверка: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --pipeline`. Это отдельный эксперимент на собственной PostgreSQL, не интеграция в рабочие воркеры, события или отчёты Anub'arak. Стенд остаётся v32, Kubernetes и корпоративный Nexus не менялись.

## jvm-pg-outage-20261121-a

[JVM-прототип: полная остановка своей PostgreSQL и восстановление WAL/jobs](benchmarks/nexus-k8s/ingress-runs/jvm-pg-outage-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлен `jvm-pg-outage-check.py` и отдельный offline WAL helper. Проверка действительно остановила и запустила **весь собственный PostgreSQL-контейнер**, сохранив его named data volume. Это отличается от предыдущего завершения одного backend.

## jvm-origin-validation-20261123-a

[JVM origin validation — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-origin-validation-20261123-a/REPORT-RU.md)

Prototype validate_target теперь требует непустой hostname и проверяет port через URL parser, запрещая port=0. Ранее http://:80 и некорректные порты могли дойти до I/O или очереди вместо немедленного отказа.

## jvm-nexus-gui-20261121-a

[JVM: сквозная приёмка через тестовый Nginx/Nexus и отдельный viewer](benchmarks/nexus-k8s/ingress-runs/jvm-nexus-gui-20261121-a/REPORT-RU.md)

21 ноября 2026. Новый режим: `python benchmarks/nexus-k8s/jvm-gui-check.py --run NEW-RUN --nexus`.

## jvm-linked-nexus-20261121-b

[JVM-прототип: связь ingress UUID со снимком сохранена в PostgreSQL](benchmarks/nexus-k8s/ingress-runs/jvm-linked-nexus-20261121-b/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_ingress_link.py` и флаг `link_ingress` у отдельного workflow. В `jvm_ingress_links_proto` сохраняются UUID snapshot и ingress, digest, origin/path, receipt HTTP/registration status, hash evidence и время записи. UUID Nginx в hex-форме нормализуется; ingress UUID уникален, snapshot FK защищает связь, удаление snapshot по retention удаляет его link каскадно.

## jvm-limit-container-20261123-a

[Контейнерная проверка JVM limits — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-limit-container-20261123-a/REPORT-RU.md)

Docker Engine снова доступен (29.8.0). В одноразовом контейнере v32 с текущим prototype-кодом, без сети, 1 CPU/256 MiB подтверждён отказ 28 некорректных конфигураций Limits. Hostile ZIP/parser regression также прошла из этого образа. Контейнеры --rm удалены.

## jvm-limit-config-20261123-a

[Проверка конфигурации JVM limits — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-limit-config-20261123-a/REPORT-RU.md)

Limits теперь отклоняет отрицательные значения, bool, float и None до загрузки/создания subprocess. Отрицательный размер read может означать чтение всего потока, поэтому такой параметр не должен попадать в child parser. Нулевые бюджеты сохранены: они используются для намеренного partial/cache-key тестирования.

## jvm-leases-20261121-a

[JVM-прототип: PostgreSQL очередь, lease и атомарное fencing](benchmarks/nexus-k8s/ingress-runs/jvm-leases-20261121-a/REPORT-RU.md)

21 ноября 2026. Добавлены `prototypes/jvm_job_queue.py` и `jvm_lease_consumer.py`. Проверка: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --leases` на собственной PostgreSQL и локальном synthetic HTTP-fixture. Рабочая очередь v32, worker/UI, Kubernetes и корпоративный Nexus не менялись.

## jvm-feeds-20261121-b

[JVM-прототип: OSV/OpenSSF для подтверждённых вложенных координат](benchmarks/nexus-k8s/ingress-runs/jvm-feeds-20261121-b/REPORT-RU.md)

21 ноября 2026. Добавлен `prototypes/jvm_inventory_feeds.py`: отдельная проверка подтверждённых Maven PURL с повторным использованием существующих `osa.scan_package` / `operations.package_advisories`. Команда теста: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --feeds`.

## jvm-cursor-shape-20261123-a

[Строгая форма quarantine cursor — 23 ноября 2026](benchmarks/nexus-k8s/ingress-runs/jvm-cursor-shape-20261123-a/REPORT-RU.md)

Исправлен разбор cursor: JSON должен быть массивом из двух строк, а не объектом. Ранее Python unpack мог принять два ключа JSON-объекта за timestamp и WAL ID. Теперь такой объект получает HTTP 400 до запроса страницы.

## jvm-corruption-20261121-a

[Исправление отказа JVM-прототипа на повреждённом DEFLATE](benchmarks/nexus-k8s/ingress-runs/jvm-corruption-20261121-a/REPORT-RU.md)

21 ноября 2026. Подтверждён дефект локального `jvm_archive_inventory.py`: некорректный поток DEFLATE внутри pom.properties выбрасывал необработанный `zlib.error: invalid block type` и обрывал весь разбор.

## java-war-20261121-a

[Приёмка Java WAR через Nginx/Nexus — 21 ноября 2026](benchmarks/nexus-k8s/ingress-runs/java-war-20261121-a/REPORT-RU.md)

Добавлен воспроизводимый режим `python benchmarks/nexus-k8s/package-ingress-check.py --war`. Ранее существовавший Maven-маршрут теперь проверен на реальном веб-архиве; код сервиса и Kubernetes-развёртывание не менялись, рабочий релиз v32. Корпоративный контур вне теста.

## go-targets-20261120-a

[Trivy Target и кратность: приёмка v11](benchmarks/nexus-k8s/ingress-runs/go-targets-20261120-a/REPORT-RU.md)

Развёрнут osa-proxy:ingress-digest-v11, manifest list `sha256:523cfe81cf27f9d04c0a961d4630af14bcae2f35af6d587b6be3901eb87032ef`.

## go-purl-20261120-a

[Go-binary внутри OCI: приёмка и кратность находок](benchmarks/nexus-k8s/ingress-runs/go-purl-20261120-a/REPORT-RU.md)

На неизменённой v10 проверен linux/amd64 `golang:1.24-alpine`, digest `sha256:757779acac4af1b349a20f357c7296097b4a0b89da4ad0e370b339060077282a`.

## go-module-20261120-a

[Standalone Go modules — v16](benchmarks/nexus-k8s/ingress-runs/go-module-20261120-a/REPORT-RU.md)

Добавлена регистрация ZIP-загрузок Go modules перед существующим Nexus. Nexus обслуживает Go proxy protocol, метаданные и архивы; Anub'arak сохраняет попытку, разбирает module/version, проверяет OSV/OpenSSF и показывает результат в GUI. Прямой контентный Go proxy внутри Anub'arak не реализован.

## gem-20261120-a

[Universal RubyGems .gem — v17](benchmarks/nexus-k8s/ingress-runs/gem-20261120-a/REPORT-RU.md)

Добавлен координатный SCA универсальных `.gem` перед существующим Nexus. Новый kind `gem`, OSV ecosystem `RubyGems`, фид `osv_gem`, фоновой планировщик `osv-gem`, кэш PostgreSQL и отдельная группа Ruby в GUI. Код пакета и native extensions не запускались.

## digest-verify-20261120-b

[OCI ingress run digest-verify-20261120-b](benchmarks/nexus-k8s/ingress-runs/digest-verify-20261120-b/REPORT.md)

Attempts: 1000; successful complete OCI pulls: 1000; concurrency: 128.

## digest-final-20261121-a

[Хранение результатов образов по digest: контроль 21 ноября 2026](benchmarks/nexus-k8s/ingress-runs/digest-final-20261121-a/REPORT-RU.md)

Изолированные Kubernetes-кластеры Anub'arak и тестового Nexus; работающий релиз v32, режим наблюдения. Запрос проходит входной Nginx с регистрацией до кэша Nexus, затем WAL и PostgreSQL. Корпоративный Nexus не изменялся.

## digest-control-20261121-a

[Контроль хранения по digest — 21 ноября 2026](benchmarks/nexus-k8s/ingress-runs/digest-control-20261121-a/REPORT-RU.md)

Проверена работа развёрнутого `osa-proxy:ingress-digest-v29` на изолированном Kubernetes: клиент → входной Nginx → тестовый Nexus → журнал WAL → PostgreSQL. Корпоративный контур не изменялся.

## digest-control-20261120-d

[Проверка хранения результатов по digest — 20.11.2026](benchmarks/nexus-k8s/ingress-runs/digest-control-20261120-d/ACCEPTANCE-RU.md)

Проверен работающий локальный Kubernetes-стенд v22. Корпоративный Nexus не затрагивался. Изменения Cargo из параллельной незавершённой разработки не развёртывались.

## composer-versioned-20261121-a

[Composer: неизменяемая публикация metadata snapshot](benchmarks/nexus-k8s/ingress-runs/composer-versioned-20261121-a/REPORT-RU.md)

К тестовому helper добавлен режим `--publish-index FILE --versioned-index`. Он сериализует JSON с сортировкой ключей, без пробелов, в UTF-8, вычисляет SHA-256 и размещает индекс под `<digest>/packages.json` в отдельном тестовом raw-hosted репозитории `osa-composer-index-pilot`. Перед записью проверяется наличие объекта: совпадающее содержимое переиспользуется, отличающееся не перезаписывается. После GET проверяются JSON и SHA-256 полученных байтов. Секрет Nexus передаётся в процесс через stdin, в отчёты не попадает.

## composer-unmapped-local-v30

[Composer без привязки: локальный кандидат v30](benchmarks/nexus-k8s/ingress-runs/composer-unmapped-local-v30/REPORT-RU.md)

Закрыт пробел учёта у ранее добавленного Composer GitHub dist-маршрута: запрос корректного вида `owner/repo/legacy.zip/<40 hex>` без утверждённой связи с package/version сохраняется до Nexus в SQLite WAL, затем в PostgreSQL. Запись имеет `composer_binding_missing`, пустые координаты, `resolved=false`; события анализа, скан и фиктивный успешный отчёт не создаются.

## composer-unmapped-20261121-a

[Composer без привязки: сквозная приёмка v30](benchmarks/nexus-k8s/ingress-runs/composer-unmapped-20261121-a/REPORT-RU.md)

Результат **PASS** на двух изолированных kind-кластерах. Путь: клиент → входной Nginx → тестовый Nexus → Anub'arak WAL → PostgreSQL → GUI. Все четыре deployment Anub'arak обновлены до v30; десять файлов приложения в работающем proxy совпадают с исходниками, доказательство сборки. Режим наблюдения сохранён.

## composer-transitive-20261121-a

[Composer: реальная транзитивная зависимость через Nexus](benchmarks/nexus-k8s/ingress-runs/composer-transitive-20261121-a/REPORT-RU.md)

Расширена приёмка Composer: новый временный проект требует **только monolog/monolog 1.27.1**. Из опубликованных метаданных перенесено его `require: psr/log ~1.0`; штатный Composer 2.8.8 сам выбрал доступную в закрытом snapshot версию **psr/log 1.1.4**. Packagist у клиента отключён, прямой require для psr/log в корневом проекте отсутствует. Проект, lock, архивы и PostgreSQL.

## composer-pagination-20261121-b

[Просмотр Composer-попыток старше 100 записей — v31-r3](benchmarks/nexus-k8s/ingress-runs/composer-pagination-20261121-b/REPORT-RU.md)

Ранее вкладка «Без координат» показывала только последние 100 записей с признаком наличия более старых. Добавлены кнопки «Более старые» и «К последним», keyset-курсор по настоящим timestamptz/UUID и валидация входного курсора. На страницу выбирается не больше 101 записи, глобальный COUNT и OFFSET не используются. API сохраняет авторизацию и Cache-Control no-store. Новая вкладка не создаёт анализ или отчёт для неизвестных координат.

## composer-oci-20261120-a

[PHP/Composer внутри реального OCI — 20.11.2026](benchmarks/nexus-k8s/ingress-runs/composer-oci-20261120-a/REPORT-RU.md)

**PASS** на текущем v24, без изменения runtime-кода и без нового rollout. В этом цикле расширено проверенное покрытие экосистем внутри образов; самостоятельный Composer/Packagist-прокси не добавлялся. Стенд изолированный, режим наблюдения; корпоративный контур не затрагивался.

## composer-normalization-20261121-a

[Composer: исключение непроверенного version_normalized](benchmarks/nexus-k8s/ingress-runs/composer-normalization-20261121-a/REPORT-RU.md)

В генераторе статического индекса обнаружен непроверенный дополнительный источник версии: из входного снимка копировалось поле `version_normalized`, хотя связь с каталогом проверялась по явному `version` и commit. Тип и согласованность дополнительного поля не проверялись. Исправлено: оно не переносится в новый packages.json. В репозитории остаётся явная версия, проверенная по каталогу; её разбор выполняет стандартный Composer.

## composer-links-20261121-a

[Composer: сохранение dependency links и реальный virtual provider](benchmarks/nexus-k8s/ingress-runs/composer-links-20261121-a/REPORT-RU.md)

Импортёр и генератор статического индекса теперь сохраняют `require`, `conflict`, `provide`, `replace`. Ранее три последних поля терялись при подготовке снимка/индекса. Их назначение описано в официальной схеме Composer. Добавлена общая проверка: JSON-объект не более 2000 связей на поле, имена до 201 символа, непустые строковые ограничения до 1024 символов без управляющих знаков. Грамматику ограничений по-прежнему разбирает Composer; это не полная реализация его schema/solver.

## composer-index-20261121-a

[Статический Composer repository через Nexus — download-only пилот](benchmarks/nexus-k8s/ingress-runs/composer-index-20261121-a/REPORT-RU.md)

Добавлен `build-composer-index.py`: построение `packages.json` из полного заданного каталога и отдельных проверенных снимков релизов. Формат `packages` и корневой репозиторий `type: composer` соответствуют официальной документации Composer. Для каждой версии повторно сверяются имя, версия и GitHub commit с утверждённой привязкой. `dist.url` переписывается на заданный входной Nginx/Nexus; source URL, скрипты и пользовательские repositories из снимков не переносятся. HTTPS обязателен; HTTP допускается только явным флагом для 127.0.0.1. Выходной файл не перезаписывается, генератор сам ничего не публикует.

## composer-import-20261121-a

[Явный импорт Composer-метаданных — 21 ноября 2026](benchmarks/nexus-k8s/ingress-runs/composer-import-20261121-a/REPORT-RU.md)

Добавлен инструмент `import-composer-metadata.py`: HTTPS-запрос только к публичному Packagist, запрет редиректов, timeout 30 секунд, максимум 16 MiB, одна явно выбранная SemVer-версия. Имя пакета и версия сверяются с метаданными; разрешён только GitHub API zipball с точным 40-символьным commit reference. URL с другим хостом, ветка вместо commit, несовпадающий reference, неоднозначная версия и конфликт существующей привязки отклоняются. Каталог ограничен 2000 записями, как в сервисе. Выходные файлы не перезаписываются; CLI сам не развёртывает изменения.

## composer-dist-20261120-a

[Composer approved dist — пилот v29](benchmarks/nexus-k8s/ingress-runs/composer-dist-20261120-a/REPORT-RU.md)

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS только для зафиксированного каталога GitHub dist.** Это ограниченный самостоятельный Composer-маршрут, не общий Packagist registry. Путь без привязки пропускается без регистрации/SCA; выдача Nexus продолжается. Режим наблюдения сохранён, корпоративный контур не менялся.

## composer-deploy-preflight-20261121-a

[Composer: проверка каталога до развёртывания](benchmarks/nexus-k8s/ingress-runs/composer-deploy-preflight-20261121-a/REPORT-RU.md)

Подтверждён дефект тестового deploy-helper: ранее перед изменением ConfigMap проверялось только, что JSON является списком. Некорректные элементы, версия или повторяющиеся пути могли попасть в конфигурацию, которую уже при запуске отвергает сервис. Исправлено: полная проверка выполняется до первого вызова kubectl. Файл читается с пределом 4 MiB, каталог — не более 2000 записей. Ошибки JSON/UTF-8, отсутствующий файл и некорректные привязки останавливают helper до обращения к кластеру.

## compat-v32-20261121

[OCI ingress run compat-v32-20261121](benchmarks/nexus-k8s/ingress-runs/compat-v32-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v31r3-20261121

[OCI ingress run compat-v31r3-20261121](benchmarks/nexus-k8s/ingress-runs/compat-v31r3-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v31-20261121

[OCI ingress run compat-v31-20261121](benchmarks/nexus-k8s/ingress-runs/compat-v31-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v30-20261121

[OCI ingress run compat-v30-20261121](benchmarks/nexus-k8s/ingress-runs/compat-v30-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v29-20261120

[OCI ingress run compat-v29-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v29-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

## compat-v26-20261120

[OCI ingress run compat-v26-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v26-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

## compat-v24-20261120

[OCI ingress run compat-v24-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v24-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

## compat-v23-20261120

[OCI ingress run compat-v23-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v23-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

## compat-v22-20261120

[OCI ingress run compat-v22-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v22-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v21-20261120

[OCI ingress run compat-v21-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v21-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v20-20261120

[OCI ingress run compat-v20-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v20-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v19-20261120

[OCI ingress run compat-v19-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v19-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v18-20261120

[OCI ingress run compat-v18-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v18-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v17-20261120

[OCI ingress run compat-v17-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v17-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v16-20261120

[OCI ingress run compat-v16-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v16-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v15-20261120

[OCI ingress run compat-v15-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v15-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v14-20261120

[OCI ingress run compat-v14-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v14-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-v13-20261120

[OCI ingress run compat-v13-20261120](benchmarks/nexus-k8s/ingress-runs/compat-v13-20261120/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 1.

## compat-composer-versioned-20261121

[OCI ingress run compat-composer-versioned-20261121](benchmarks/nexus-k8s/ingress-runs/compat-composer-versioned-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-composer-transitive

[OCI ingress run compat-composer-transitive](benchmarks/nexus-k8s/ingress-runs/compat-composer-transitive/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-composer-normalization

[OCI ingress run compat-composer-normalization](benchmarks/nexus-k8s/ingress-runs/compat-composer-normalization/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-composer-links

[OCI ingress run compat-composer-links](benchmarks/nexus-k8s/ingress-runs/compat-composer-links/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-composer-index-20261121

[OCI ingress run compat-composer-index-20261121](benchmarks/nexus-k8s/ingress-runs/compat-composer-index-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-composer-import-20261121

[OCI ingress run compat-composer-import-20261121](benchmarks/nexus-k8s/ingress-runs/compat-composer-import-20261121/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## compat-android-aar

[OCI ingress run compat-android-aar](benchmarks/nexus-k8s/ingress-runs/compat-android-aar/REPORT.md)

Attempts: 2; successful complete OCI pulls: 2; concurrency: 2.

## cargo-20261120-a

[Cargo / crates.io — сквозная приёмка v23, 20.11.2026](benchmarks/nexus-k8s/ingress-runs/cargo-20261120-a/REPORT-RU.md)

**PASS** на двух изолированных Kubernetes-кластерах. Режим наблюдения сохранён. Корпоративный Nexus не изменялся.

## android-aar-20261121-a

[Android AAR: сквозная приёмка Maven-маршрута](benchmarks/nexus-k8s/ingress-runs/android-aar-20261121-a/REPORT-RU.md)

Добавлен повторяемый режим `package-ingress-check.py --aar`. Расширение `.aar` уже разрешалось парсером; в этом цикле подтверждена его реальная работа, а не добавлен новый движок анализа. Проверен артефакт **com.facebook.soloader:soloader:0.10.5** через клиент HTTP → входной Nginx → тестовый Nexus → Anub'arak → PostgreSQL → OSV → GUI.

## almalinux-rpm-20261120-a

[AlmaLinux / RPM внутри OCI — приёмка на v27](benchmarks/nexus-k8s/ingress-runs/almalinux-rpm-20261120-a/REPORT-RU.md)

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS для описанного пути и ограничений**. Расширено проверенное покрытие RPM-компонентов внутри образов; runtime и конфигурация развёртывания не менялись. Два локальных Kubernetes-кластера, режим наблюдения, корпоративный контур не затронут.


### Проверка топологии Nexus и фиксация CI

Добавлен read-only аудит remote upstream локального Nexus с обезличенным результатом и ненулевым кодом при неполной проверке. Зафиксированы успешный CI текущей версии и REST 403, оставляющий проверку cold miss открытой.

### Разделение документации сервиса и испытаний

README содержит устройство, запуск и интеграцию сервиса. Результаты пилотов, нагрузочных испытаний и SLA-проверок расположены отдельно. Полный прежний README сохранён как история реализации с исправленными относительными ссылками.

### Название Anub'arak

Обновлены название продукта в GUI, документации и схемах; ссылки на GitHub в документации преобразованы в обычный текст. Идентификаторы окружения, заголовки и ресурсы сохраняют совместимость. Технические endpoints Composer API/codeload и исходные машинные доказательства не изменены.

### Аудит upstream тестового Nexus

Исправлено обращение к административному REST в read-only аудите: localhost внутри Nexus вместо artifact-only ingress. Подтверждена upstream-зависимость трёх репозиториев от Anub'arak. Доказательства пишутся в отдельные каталоги; настройки Nexus не меняются.

### SLA: разрыв соединения регистрации

В Nginx fault-набор добавлен принудительный TCP reset регистрации и контроль целостности прямого маршрута. Повторные прогоны сохраняются в уникальные каталоги. Проверка выполнена на изолированных контейнерах; конфигурация Nexus не менялась.

### SLA: потеря ответа upload и усечённый артефакт

Добавлены fault-проверки отсутствия повторного POST после upstream reset и отклонения неполного тела клиентом. Проверены на изолированном Nginx, без изменений Nexus.

### Nginx: загрузка артефактов больше 1 MiB

Альтернативный availability-first шаблон делегирует ограничение размера загрузки Nexus вместо неявного Nginx-лимита 1 MiB. Добавлены проверки двух входов с POST 2 MiB и точным сравнением тела.

### Nginx: потоковая передача upload

В альтернативном шаблоне отключена буферизация тела запроса. Оба входа проверены неполной отправкой 2 MiB POST: upstream получает запрос до завершения загрузки, итоговое тело совпадает.

### SLA: chunked PUT без Content-Length

Проверена потоковая передача PUT 2 MiB в chunked framing на обоих входах альтернативного Nginx, включая начало upstream до получения полного тела и точное сравнение результата.
