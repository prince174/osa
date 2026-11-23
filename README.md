# OSA Proxy

**SLA-блокер:** текущий strict Nginx с `auth_request` может остановить скачивания при отказе OSA. Production SLA пока не подтверждён. [Проблемы, проверки и результаты](docs/NEXUS-SLA-CHECKLIST.md).

[SLA Nexus: текущие проблемы и результаты](docs/NEXUS-SLA-CHECKLIST.md)

[Сводка пилотов и нагрузки](docs/PILOTS-RU.md) · [Интерактивные схемы](docs/osa-pilots.html) · [draw.io](docs/osa-pilots.drawio) · [Changelog](CHANGELOG.md)

**JVM restart regression повторена на текущем prototype-коде:** SIGKILL/rollback/replacement, renewal и retry прошли. Helper поддерживает отдельный `--run`, прежние evidence не перезаписываются. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-restart-regression-20261123-a/REPORT-RU.md). Рабочий v32 не менялся.

**JVM prototype runtime:** отказ соединения до claim теперь возвращает deferred, initial acquire/claim ограничен 5 секундами. Controlled pool-failure и configuration regression прошли. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-preclaim-outage-20261123-a/REPORT-RU.md). Рабочий v32 не менялся.

[Сводка готовности и границы JVM-прототипа](docs/STATUS-RU.md) — кратко о том, что проверено и что ещё не включено в v32.

**JVM prototype lease:** renewal больше не сокращает действующую аренду при меньшем новом интервале. Проверка на своей PostgreSQL и полная lease/workflow-регрессия прошли. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-renew-monotonic-20261123-a/REPORT-RU.md). Рабочий v32 не менялся.

**JVM prototype worker:** lease/renewal/backoff проверяются до claim; 11 неверных конфигураций отклонены без pool/network. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-worker-config-20261123-a/REPORT-RU.md). Рабочий v32 не менялся.

**JVM prototype origins:** пустой hostname и неверный/нулевой порт отклоняются до I/O. 7 negative/4 positive cases и lease/workflow-регрессия прошли. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-origin-validation-20261123-a/REPORT-RU.md). Рабочий v32 не менялся.

**Quarantine prototype API:** cursor теперь строго массив из двух строк; JSON-объект отклоняется с 400. Полная проверка 205 записей на отдельной PostgreSQL прошла. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-cursor-shape-20261123-a/REPORT-RU.md). Рабочий v32 не менялся.

**JVM limits:** отрицательные и неверно типизированные бюджеты отклоняются до I/O; 28 случаев и локальная parser-регрессия прошли. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-limit-config-20261123-a/REPORT-RU.md). Docker Engine недоступен, контейнерные проверки не выполнялись.

**JVM-прототип: проверена ограниченная очистка quarantine payload с tombstones.** ACK повторно проверяется под lock, неизвестные/активные/corrupt данные сохраняются; rollback и старый WAL replay не теряют идентичность. В своей тестовой БД удалены 4 payload, сохранены 4 metadata tombstones; review expired ID даёт 410. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-purge-20261122-b/REPORT-RU.md). Cleaner по умолчанию выключен, рабочий v32 не менялся.

**JVM-прототип: добавлен отдельный token-auth read-only API просмотра quarantine.** Metadata/ACK без raw payload, страницы 1–100, 205 записей с одинаковым временем просмотрены без дублей; проверены скрытие sensitive fixture и integrity-статусы. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-review-20261122-b/REPORT-RU.md). Redrive/удаления и рабочая GUI-интеграция не включены; v32 не менялся.

**JVM-прототип: добавлен учёт WAL ACK для будущей ротации quarantine.** Unknown ACK закрепляет evidence; срок начинается от ACK, повторно обнаруженный WAL сбрасывает старый watermark. Проверены окна сбоя и read-only preview: удалено 0 строк. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-ack-20261122-b/REPORT-RU.md). Очистка и рабочий v32 не менялись.

**JVM-прототип: некорректные WAL-envelopes сохраняются в PG quarantine до ACK.** Проверены точные bytes JSON/UTF8, потерянный ACK/replay, сохранение WAL при ошибке БД и продвижение корректного job. Конфликт ID остаётся pending для оператора, без подмены evidence. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-wal-quarantine-20261121-a/REPORT-RU.md). Флаг выключен по умолчанию, рабочий v32 не менялся.

**JVM-прототип: устранена подтверждённая блокировка PG-очереди poison job.** Повреждённые payload изолируются в dead с сохранением evidence; следующий корректный job проходит. Проверены конкуренция, предел 32 quarantine за claim и 44 bad / 2 queue done; lease/workflow-регрессия прошла. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-poison-fixed-20261121-b/REPORT-RU.md). Это queue-only тест, не новые сканы; v32 не менялся.

**JVM-прототип: проверен stop/start всей отдельной PostgreSQL.** Во время остановки новый job сохранён отдельным offline-процессом в FULL WAL; после запуска БД доставлен и обработан. Исходный job восстановлен на attempt=2, итог 2 done / 2 snapshots / 2 links без дублей. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-pg-outage-20261121-a/REPORT-RU.md). Короткий synthetic test, не длительный outage; v32 и его ресурсы не менялись.

**JVM-прототип: проверен реальный kill/restart worker-контейнера.** Автоматическое renewal удержало lease дольше исходного срока; SIGKILL до commit откатил доказательства, новый процесс завершил attempt=2 без дублей. Контролируемый сбой также прошёл automatic retry/backoff. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-real-restart-20261121-a/REPORT-RU.md). PostgreSQL весь тест работала; штатный worker v32 не менялся.

**JVM-прототип: добавлена PG-очередь stored/processing/done и lease fencing.** Проверены конкурентный claim, retry/backoff, dead после исчерпания попыток и rollback доказательств устаревшего worker; завершение и snapshot атомарны. WAL enqueue replay без дублей прошёл. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-leases-20261121-a/REPORT-RU.md). Это controlled test, не реальный restart worker и не рабочая очередь v32.

**JVM-прототип: cache hit сохраняет исходный ingress receipt из внутреннего WAL-job.** Gated consumer подтверждает WAL после PG commit; проверены обрыв worker DB-соединения до commit и replay после потери ack без дублей. Итог двух заданий: 2 links, 0 pending, без повторных HTTP. [Протокол и границы](benchmarks/nexus-k8s/ingress-runs/jvm-wal-cache-20261121-b/REPORT-RU.md). Это локальный controlled test; штатная очередь/worker/UI v32 не менялись.

**JVM-прототип: связь UUID загрузки и snapshot теперь в PostgreSQL**, с FK, уникальностью, replay и проверкой целостности. Свежий прогон через тестовый Nexus показал сохранённый UUID в отдельном GUI и сверил его с done-событием v32; 67 PURL/16 находок/12 unknown. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-linked-nexus-20261121-b/REPORT-RU.md). Штатная очередь/worker и основной UI пока не подключены.

**JVM-прототип прошёл полный путь через тестовый Nginx/Nexus.** Receipt новой WAR-загрузки сверен с PostgreSQL v32; отдельный nested workflow сохранил 67 PURL/16 находок/12 unknown и показал тот же snapshot в браузере. [Корреляция и скриншот](benchmarks/nexus-k8s/ingress-runs/jvm-nexus-gui-20261121-a/REPORT-RU.md). Это отдельный анализатор/viewer; штатный nested worker в v32 ещё не включён.

**JVM-прототип: отдельный GUI исторического отчёта проверен в браузере.** Видны partial/unknown, 67 PURL, 16 находок, 12 неизвестных JAR, пути и OSV-ссылки. Пройдены токен/ошибки UUID, безопасное отображение synthetic HTML и регрессия API. [Скриншот и протокол](benchmarks/nexus-k8s/ingress-runs/jvm-viewer-20261121-a/REPORT-RU.md). Временный viewer остановлен; рабочий интерфейс v32 не менялся.

**JVM-прототип: проверен отдельный read-only API отчётов по UUID.** Авторизация до чтения, явные historical/partial/unknown, 67 PURL/16 находок/12 неизвестных JAR; ошибки 400/401/404/409 и лимит ответа 413 проверены. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-report-api-20261121-b/REPORT-RU.md). Маршрут пока не подключён к рабочему API/GUI, v32 не менялся.

**JVM-прототип: проверена порционная ротация snapshots/inventory.** Независимые сроки, порядок удаления с учётом FK, сохранение свежих ссылок и активных запросов, SKIP LOCKED и rollback прошли на отдельной PostgreSQL. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-retention-20261121-b/REPORT-RU.md). В рабочий scheduler и GUI эти сроки ещё не подключены; OCI retention и v32 не менялись.

**JVM-прототип: единый request workflow проверен целиком** — загрузка/SHA → отдельный parser → inventory → OSV → снимок в своей PostgreSQL. Реальный WAR: 67 PURL, 16 находок, 12 unknown JAR. Проверены общий rollback, одна обработка конкурентного UUID, исторический replay и новая оценка после истечения кэша. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-workflow-20261121-a/REPORT-RU.md). Рабочие events/GUI и ротация ещё не подключены; v32 не менялся.

**JVM-прототип: оценки фидов сохраняются отдельными снимками в тестовой PostgreSQL.** Проверены конкурентная запись/replay по UUID, сохранение истории 16 находок, rollback, привязка к inventory и обнаружение повреждённых данных/source. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-snapshots-20261121-b/REPORT-RU.md). Это отдельные экспериментальные таблицы; рабочие events/GUI и ротация ещё не подключены, v32 не менялся.

**JVM-прототип: подтверждённые вложенные PURL проверены OSV.** У Wicket WAR локально проверены 67 PURL: 16 advisory-находок у 9 компонентов; 12 JAR без координат сохраняют итог `partial`. Свежий PostgreSQL-кэш работает без сети, истёкший при отказе даёт явную ошибку; флаги уязвимостей/ВПО проверены synthetic-контролями. [Доказательства](benchmarks/nexus-k8s/ingress-runs/jvm-feeds-20261121-b/REPORT-RU.md). В рабочем GUI эти вложенные находки пока не отображаются; v32 не менялся.

**JVM-прототип: ZIP parser вынесен в прерываемый процесс.** Добавлены Linux resource limits, wall timeout и ограничения stdout/stderr. Проверены остановка/сбор child при timeout и отмене, переполнение вывода и восстановление; реальный WAR снова сохранил те же 67 PURL. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-process-20261121-a/REPORT-RU.md). Это ресурсная изоляция локального прототипа, не полноценный sandbox; рабочий v32 не менялся.

**JVM-прототип: соединены загрузка → SHA-256 → разбор → PostgreSQL.** Проверены отказы HTTP/redirect/размер/digest, одна загрузка при конкуренции и повтор без HTTP; limits входят в ключ кэша. Реальный WAR дал сохранённые 67 PURL и 12 JAR без координат. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-pipeline-20261121-b/REPORT-RU.md). Пока это отдельная БД и экспериментальный pipeline; рабочие Nexus/events/фиды/GUI не подключены.

**JVM-прототип: проверено хранение инвентаря в отдельной PostgreSQL** по паре digest/версия парсера, без перезаписи доказательств. Конкурентная вставка, replay без дублей, rollback и обнаружение повреждённого JSON прошли на 67 PURL реального WAR. [Протокол](benchmarks/nexus-k8s/ingress-runs/jvm-store-20261121-b/REPORT-RU.md). Это локальная проверка; рабочие воркеры/фиды/GUI и OCI-кэш не менялись.

**JVM-прототип: исправлен отказ на повреждённом DEFLATE.** Ошибка одного вложенного файла теперь даёт `partial` с причиной и путём, не прерывая чтение исправного JAR; неуспешные чтения расходуют общий бюджет. CRC/повреждения/лимиты проверены, реальный WAR повторно дал те же 67 PURL. [Отчёт](benchmarks/nexus-k8s/ingress-runs/jvm-corruption-20261121-a/REPORT-RU.md). Изменение пока только в локальном прототипе, рабочий v32 не менялся.

**Локальный прототип вложенных JVM-архивов:** на том же Wicket WAR получены 67 Maven PURL из pom.properties; у 12 JAR координаты не подтверждены. Проверены лимиты ZIP/рекурсии и повреждённые метаданные. [Результат и ограничения](benchmarks/nexus-k8s/ingress-runs/jvm-war-inventory-20261121-a/REPORT-RU.md). В рабочие воркеры/фиды/БД/GUI прототип пока не подключён; действующий WAR-анализ остаётся по корневым координатам.

**Java WAR проверен через тестовый Nexus:** добавлен режим `package-ingress-check.py --war`; настоящий Apache Wicket WAR прошёл сверку публичного SHA/POM/ZIP, две загрузки с отдельными UUID, PostgreSQL, свежий OSV-кэш и GUI отчёта №3604. Maven/npm регрессия — 6/6. Проверяются координаты WAR; 77 вложенных JAR не анализируются рекурсивно. [Приёмка и ограничения](benchmarks/nexus-k8s/ingress-runs/java-war-20261121-a/REPORT-RU.md).

**Хранение по digest перепроверено на v32:** 1000 новых полных OCI-загрузок через Nginx/Nexus, 1000 done/reused в PostgreSQL, без потерь и дублей; p95 243 мс. Живая сверка прежнего миллионного прогона: 1 000 000 done/reused. Настройки сроков в GUI и проверки неизвестного/просроченного digest и очистки прошли. [Отчёт и ограничения](benchmarks/nexus-k8s/ingress-runs/digest-final-20261121-a/REPORT-RU.md).

**Локальная готовность миграции проекции:** экспериментальный installer публикует маркер только вместе с завершённым backfill/триггерами; два параллельных запуска выполняют установку один раз. Повтор готовой версии пропускает rebuild, несовпадение SQL/структуры требует явной миграции. Проверены rollback до публикации, активный reader, отключённый/изменённый trigger и неподходящий PK. [Результаты](benchmarks/nexus-k8s/ingress-runs/projection-readiness-20261121-a/REPORT-RU.md). Helper пока не подключён к приложению или Kubernetes; действующий сервис остаётся v32.

**Цена записи проекции измерена локально:** восемь SQL-прогонов по 20 000 событий, batches 2048, порядок ABBA. У экспериментальной проекции INSERT занял примерно на 56% больше времени и дал на 30% больше PostgreSQL WAL; фазовый UPDATE — примерно на 9% больше времени, без дополнительных изменений строк проекции и без роста WAL в этих замерах. [Протокол и ограничения](benchmarks/nexus-k8s/ingress-runs/projection-writecost-20261121-a/REPORT-RU.md). Это существенный компромисс, который ещё предстоит проверить через Nexus; рабочий стенд остаётся v32 без проекции.

**Локальная проверка миграции проекции и WAL:** при заблокированной записи events получены 2000 HTTP-подтверждений регистрации для 1000 уникальных попыток; все записи оставались в SQLite WAL. После снятия блокировки два drainer доставили их без потерь и дублей, повтор после имитации потерянного ACK не увеличил счётчики. Проверены rollback backfill и продолжение приёма после удаления проекции. [Доказательства и границы](benchmarks/nexus-k8s/ingress-runs/projection-migration-wal-20261121-a/REPORT-RU.md). Это тест отдельной БД и API регистрации, без Nexus/загрузок/сканирования; Kubernetes по-прежнему работает на v32 без проекции.

**Локальный прототип ускорения счётчиков:** узкая транзакционная проекция events проверена на отдельной PostgreSQL с 1 млн синтетических SQL-записей. Точный результат совпал с исходным запросом; объём heap и обращения к буферам уменьшились примерно в 4 раза, время SELECT — 144–198 мс против 348–366 мс в этом тесте. Проверены replay, rollback, параллельные записи, MVCC, изменения полей и удаление/ротация. [Код, результаты и ограничения](benchmarks/nexus-k8s/ingress-runs/repository-projection-20261121-a/REPORT-RU.md). **На Kubernetes прототип не применён, сервис остаётся v32.** Это не миллион загрузок или анализов.

Добавлен [read-only профилировщик точного среза репозиториев](benchmarks/nexus-k8s/repository-query-profile.py). Четыре ограниченных EXPLAIN ANALYZE/BUFFERS прохода на тестовом стенде заняли 2,76–5,01 с и показали чтение около 1,34 ГиБ блоков вне PostgreSQL shared buffers на каждый расчёт, без temporary spill. Режим `--io-timing` действует только в диагностической сессии и восстанавливает настройку. [Профиль, ресурсы и ограничения выводов](benchmarks/nexus-k8s/ingress-runs/repository-profile-io-20261121-a/REPORT-RU.md). Конфигурация сервиса и данные этим инструментом не изменяются; причина исторического 504 пока не доказана.

**Нагрузочная проверка списка репозиториев на v32:** 10 000 полных OCI-загрузок одного сохранённого digest, максимум 48 одновременно, без ошибок и потерь. Параллельное чтение точных счётчиков прошло с HTTP 200: 3,890 с, кэш 1 мс, обновление после TTL 16,697 с. Последний результат совпал с 2 977 137 событиями в БД на момент среза; все 10 000 событий прогона завершены с reuse. Новый [monitor helper](benchmarks/nexus-k8s/repository-load-monitor.py) и [отчёт с очередью/CPU/RAM](benchmarks/nexus-k8s/ingress-runs/repository-load-20261121-a/REPORT-RU.md) сохраняют результаты. Это ограниченная проверка кэшированного пути, не 10 000 запусков Trivy.

**v32 — устойчивость списка репозиториев:** для точного агрегирования выделен SQL-таймаут 45 секунд вместо общего 15-секундного; остальные запросы сохраняют прежний лимит. Кэш 30 секунд отсчитывается после готовности результата. При таймауте возвращается понятный HTTP 503 с Retry-After: 5, сохраняется traceback, повторные запросы в эти пять секунд не запускают новое агрегирование. На стенде первый запрос после рестарта приложения занял 10,589 с, повторный — 1 мс; сумма совпала с 2 967 129 событиями PostgreSQL на момент среза. [Проверки и границы исправления](benchmarks/nexus-k8s/ingress-runs/repository-resilience-20261121-a/REPORT-RU.md). Первопричина прежнего разового HTTP 504 не доказана; это ограниченная защита чтения, а не ускорение SQL или подтверждение работы при любом дефиците ресурсов.

**Android AAR принят через существующий Maven-маршрут:** `com.facebook.soloader:soloader:0.10.5`, две реальные загрузки через Nginx/Nexus, публичный SHA-256, POM packaging, ZIP/manifest/classes.jar, PostgreSQL, свежий OSV и GUI-отчёт **3573** проверены. Повторяемая проверка: `python benchmarks/nexus-k8s/package-ingress-check.py --aar`. Это SCA по Maven-координатам; вложенные библиотеки и содержимое Android bytecode отдельным сканером не анализируются. [Отчёт и ограничение первого GUI-запроса](benchmarks/nexus-k8s/ingress-runs/android-aar-20261121-a/REPORT-RU.md).

Composer metadata теперь сохраняют `require`, `conflict`, `provide`, `replace` с проверкой структуры и размера. На настоящем Composer офлайн проверены разрешение virtual package, `self.version` replacement и отклонение конфликтующих версий. Через тестовый Nexus отдельно проверен реальный `monolog/monolog`, удовлетворяющий `psr/log-implementation 1.0.0`: скачаны только два физических пакета, оба учтены и проанализированы; фиктивного скана virtual package нет. [Отчёт](benchmarks/nexus-k8s/ingress-runs/composer-links-20261121-a/REPORT-RU.md). Полнота установки PHP-проектов по-прежнему не заявляется.

**Проверена транзитивная Composer-загрузка:** проект требует только `monolog/monolog 1.27.1`, штатный Composer сам разрешает `psr/log ~1.0` в 1.1.4 и скачивает оба ZIP через тестовый Nexus. Публичные SHA, отдельные UUID, завершённые сканы и отчёты **3553/3555** в GUI подтверждены. Каталог теперь содержит четыре версии трёх пакетов; старые привязки сохранены. [Сквозная приёмка](benchmarks/nexus-k8s/ingress-runs/composer-transitive-20261121-a/REPORT-RU.md). Это проверка разрешения и загрузки одной цепочки зависимостей, не полной установки PHP-проектов.

Генератор Composer-индекса больше не переносит непроверенное поле `version_normalized` из снимка: используется явная версия, связанная с каталогом, а нормализацию выполняет штатный клиент. Подставные значение, неверный JSON-тип и null этого поля не меняют результат генерации. Новый immutable snapshot проверен стандартным Composer до загрузки, PostgreSQL, OSV и GUI; прежний snapshot сохранён. [Отчёт](benchmarks/nexus-k8s/ingress-runs/composer-normalization-20261121-a/REPORT-RU.md).

**Версионируемые Composer metadata snapshots:** тестовый helper поддерживает `--publish-index ... --versioned-index`. Канонический JSON публикуется по пути `<sha256>/packages.json`; хеш проверяется по полученному ответу. Повторная публикация того же содержимого использует существующий объект, старый корневой индекс сохраняется. Стандартный Composer проверен с закреплённым snapshot URL; mutable `latest` не переключается автоматически. [Отчёт и доказательства идемпотентности](benchmarks/nexus-k8s/ingress-runs/composer-versioned-20261121-a/REPORT-RU.md).

**Статический Composer repository для теста загрузки:** добавлен [генератор packages.json](benchmarks/nexus-k8s/build-composer-index.py) из проверенного каталога и снимков метаданных. Он переписывает `dist.url` на заданный входной Nexus/Nginx и отклоняет неполные или конфликтующие снимки. На изолированном Nexus размещён immutable raw-hosted `osa-composer-index-pilot`: штатный Composer прочитал `packages.json` как репозиторий `type: composer` и скачал архив через регистрируемый маршрут. [Приёмка до PostgreSQL, OSV и GUI](benchmarks/nexus-k8s/ingress-runs/composer-index-20261121-a/REPORT-RU.md). Это download-only пилот с минимальными метаданными двух выбранных версий, не полный Packagist/P2 gateway и не проверенная схема установки произвольных PHP-проектов.

Добавлен [импортёр одной явной Composer-версии](benchmarks/nexus-k8s/import-composer-metadata.py): он получает метаданные с публичного Packagist, проверяет имя/версию и точный GitHub commit, объединяет их с существующим каталогом без замены конфликтующих привязок и записывает отдельный provenance JSON с SHA-256 метаданных. Сам импортёр не меняет БД или Kubernetes и не перезаписывает выходные файлы. На изолированном стенде версия `symfony/process 4.4.1` прошла импорт, доставку каталога четырём компонентам, обычный Composer → Nexus → PostgreSQL → OSV → GUI. [Результат и ограничения](benchmarks/nexus-k8s/ingress-runs/composer-import-20261121-a/REPORT-RU.md).

Пример подготовки нового файла для просмотра:

```powershell
python benchmarks/nexus-k8s/import-composer-metadata.py --package symfony/process --version 4.4.1 --base benchmarks/nexus-k8s/ingress-runs/composer-dist-20261120-a/approved-bindings.json --output approved-next.json
```

Для применения **только на локальном тестовом стенде** передайте полный проверенный каталог через `OSA_TEST_COMPOSER_BINDINGS_FILE` в `deploy-ingress.py`. Сверьте исходный каталог с действующим, чтобы не потерять более новые привязки. Helper обновляет ConfigMap и checksum-аннотацию всех четырёх потребителей, дожидаясь их перезапуска. Для рабочего контура используйте штатное управление конфигурацией `OSA_COMPOSER_DIST_BINDINGS`. Это явный импорт выбранной версии, не автоматический registry/P2 gateway; архивы проверяются по SHA отдельно, старые записи «Без координат» не переписываются.

Перед первым обращением к Kubernetes deploy-helper проверяет переданный Composer-каталог целиком: формат записей, версии, пути, уникальность, лимит 2000 записей и размер файла до 4 MiB. Ошибочный файл не меняет ConfigMap и не запускает перезапуск pod. Импортёр и deploy-helper используют общий `composer_catalog.py`; одинаковые дубли в исходном каталоге тоже отклоняются, а повторный импорт уже существующей корректной привязки остаётся идемпотентным. [Проверка защиты развёртывания](benchmarks/nexus-k8s/ingress-runs/composer-deploy-preflight-20261121-a/REPORT-RU.md).

**v31-r3:** вкладка **Без координат** теперь позволяет открыть записи старше первых 100 кнопкой «Более старые» и вернуться «К последним». API возвращает `next_cursor`, который передаётся URL-кодированным параметром `before`; курсор содержит дату и UUID. Постраничный просмотр не использует OFFSET и глобальный COUNT. На временной PostgreSQL проверены 205 записей с одинаковым временем, вставка новых строк и удаление граничной записи между страницами — пропусков и дублей исходного набора нет. [Отчёт, браузерная проверка и регрессии](benchmarks/nexus-k8s/ingress-runs/composer-pagination-20261121-b/REPORT-RU.md).

**v30 развёрнут и проверен на изолированном Kubernetes:** поддерживаемые GitHub Composer dist-пути без утверждённой привязки сохраняются в WAL/PostgreSQL с причиной `composer_binding_missing`, пустыми координатами и без фиктивного скана. Вкладка **Без координат** и защищённый `/api/unmapped-downloads` показывают последние 100 таких попыток. Их срок хранения равен сроку событий; ожидающие разрешения OCI-теги эта очистка не удаляет. Остальные неподдерживаемые формы URL по-прежнему пропускаются. Автоматического восстановления координат и анализа старых записей после добавления привязки пока нет. [Сквозная приёмка через Nexus и GUI](benchmarks/nexus-k8s/ingress-runs/composer-unmapped-20261121-a/REPORT-RU.md); [предшествующая локальная проверка](benchmarks/nexus-k8s/ingress-runs/composer-unmapped-local-v30/REPORT-RU.md).

Проверка 21 ноября: [хранение по digest и свежий контроль через Nexus](benchmarks/nexus-k8s/ingress-runs/digest-control-20261121-a/REPORT-RU.md). На v29 выполнены 1000 полных загрузок при 128 одновременных запросах: 1000 done/reused в PostgreSQL, без потерь и дублей; p95 318,996 мс. Повторная живая сверка прежнего миллионного прогона подтвердила 1 000 000 done/reused. Неизвестный и просроченный digest, конкуренция и очистка повторно проверены на временной PostgreSQL.

## Сохранение при отказе PostgreSQL

События загрузок и логи OSA сначала коммитятся в дисковый журнал SQLite WAL (`synchronous=FULL`), затем доставляются в PostgreSQL в фоне. UUID события сохраняется при повторной доставке; уникальные ключи исключают дубли событий, `stored` и логов. Последний блок тела артефакта передаётся после записи события на диск. При недоступной БД уже работающий прокси продолжает сохранять события; свежий процесс ожидает PostgreSQL перед запуском HTTP.

При завершении логгер ждёт доставки до пяти секунд. Если записи остались в журнале, в stderr выводится предупреждение об их сохранении на диске; следующий процесс продолжит доставку. Проверка отказа, восстановления и завершения запускается командой `./benchmarks/nexus-k8s/run-durability.ps1` на изолированных контейнерах.

При обновлении воркеры и обновлятор БД ожидают завершения миграции UUID событий и создания валидного уникального индекса `events_observation_id`. Одного наличия таблиц предыдущей версии для старта недостаточно. Этот сценарий также проверяется указанным тестом.

Compose подключает постоянный `spool_data`, Kubernetes — PVC `osa-spool` на 10 GiB. Не заменяйте его на `emptyDir`. `OSA_SPOOL_DIR` по умолчанию `/var/lib/osa-spool`, `OSA_SPOOL_RESERVE_BYTES` — 64 MiB: при исчерпании резерва новая запись отклоняется, загрузка не подтверждается полностью. Предусмотрите мониторинг и увеличение диска под длительность возможного простоя БД. Существующие файлы журналов сохраняйте при обновлении и замене pod.

Текущая Kubernetes-схема использует RWO block volume и размещает компоненты OSA на узле PostgreSQL. SQLite WAL требует POSIX-файловую систему на одном узле; NFS/RWX для этих журналов не поддерживается. Потеря самого PVC этой схемой не покрыта. Логи внешних Nexus/Nginx требуют отдельного сборщика.

Для отдельного анализа каждого **наблюдаемого OSA** Maven/npm-пакета задайте `OSA_SCAN_EVERY_EVENT=1` у прокси и воркеров. Для образов действует отдельное правило: Trivy запускается только при отсутствии действующего результата по digest в PostgreSQL. Этот результат переиспользуется и при включённом `OSA_SCAN_EVERY_EVENT`. Каждая попытка загрузки через входной Nginx регистрируется отдельно, включая выдачу из кэша Nexus. Blob-слои и служебные HTTP-запросы не считаются отдельными компонентами.

## Регистрация перед Nexus и результаты образов по digest

```text
CI → входной Nginx ──auth_request──→ OSA /api/downloads → постоянный WAL → PostgreSQL
        │                          ответ после записи на диск
        └────────────────────────→ Nexus → кэш или OSA upstream → внешний реестр

PostgreSQL: download_attempts → events / states → image_results[digest]
                                            ├─ результат есть → новое решение политики, без Trivy
                                            └─ результата нет → аренда digest → Trivy → запись результата
```

Готовый шаблон: [deploy/nginx-osa-ingress.conf.template](deploy/nginx-osa-ingress.conf.template). Он предназначен для `/etc/nginx/templates/default.conf.template` официального образа Nginx. Настройте `map` под **фактические имена proxy/group-репозиториев** Maven и npm. Docker-вход показан на отдельном порту 5501. Сохраните свой внешний TLS-виртуальный хост и существующую маршрутизацию hosted-репозиториев.

Параметры окружения Nginx: `NEXUS_HOST`, `NEXUS_DOCKER_HOST`, `OSA_INGRESS_HOST` (`DNS:port` приватного TLS-входа OSA), `OSA_TLS_NAME` (имя из сертификата), `OSA_INGRESS_TOKEN` (отдельный секрет). Добавьте доверенный CA в `/etc/nginx/osa-ca/ca.crt`. Проверка сертификата включена. В TLS-шлюзе OSA маршрут `/internal/ingress` направляется на `osa-admin:8081/api/downloads`; вход ограничивается адресами Nginx. Токен `OSA_INGRESS_TOKEN` должен совпадать у прокси OSA и входного Nginx. Административный токен GUI для этой интеграции не используйте.

На каждом переходе требуются явные upstream keepalive-пулы: входной Nginx → TLS-вход OSA → API OSA, а также Nginx → Nexus. Шаблон использует `osa_registration`, `nexus_packages`, `nexus_docker`, HTTP/1.1 и пустой заголовок Connection. В TLS-шлюзе OSA также используйте upstream-пулы для admin и artifact API. Это проверено повторным стресс-тестом после выявленного исчерпания временных TCP-портов в первоначальной конфигурации. Обычные запросы к Nexus продолжают идти прежним маршрутом. Отказ регистрации — например, отсутствие связи с OSA или заполнение её дискового журнала — прекращает запрос; успешный ответ Nexus без регистрации не допускается. При недоступности PostgreSQL уже работающая OSA может подтверждать запись в постоянный журнал. Анализ загрузку не задерживает. В ответе Nginx возвращается `X-OSA-Request-ID` для сверки с `download_attempts.id` и `events.observation_id`.

`image_results` хранит один завершённый результат на SHA-256 digest: время, версию Trivy, находки, инвентарь и настройки фидов. Ошибка не считается готовым результатом. Аренда `image_scan_leases` не позволяет разным воркерам одновременно сканировать один digest даже через разные репозитории. Повторные попытки получают собственные события и оценки действующей политики, ссылающиеся на общий digest. Изменение политики не требует повторного Trivy. Находки относятся к дате сохранённого скана: обновление фидов само по себе не запускает Trivy повторно для известного digest до истечения его срока.

Для mutable-тегов входной Nginx пишет `Docker-Content-Digest` **фактического ответа Nexus** в ежедневный структурированный журнал на постоянном volume. [Доставщик](deploy/nginx-completion.py) отправляет его на `/internal/complete` → `/api/downloads/complete` и сохраняет позицию чтения только после подтверждения OSA. Поэтому анализ привязан к выданному содержимому, даже если внешний тег уже изменился. Отсутствующий digest оставляет явную ошибку/ожидание, без подстановки результата нового запроса во внешний реестр. Для OCI index Trivy использует платформу воркера; пилот проверен на Linux/amd64.

Доставщик запускается рядом с Nginx с общим постоянным `/var/lib/osa-ingress`, доверенным CA и тем же отдельным токеном. `OSA_COMPLETION_URL` указывает на приватный TLS-маршрут `/internal/complete`. Маршрут `/internal/ingress-settings` направляется на `/api/downloads/settings`: доставщик получает только режим очистки и срок логов из GUI. Инициализация каталога в тестовом манифесте задаёт владельца 101, группу 10001 и права 2775; это позволяет Nginx писать журнал, а доставщику читать его и вести контрольную позицию. Для другого образа Nginx проверьте UID рабочего процесса. Удаляются только полностью подтверждённые старые ежедневные файлы; непрочитанный остаток сохраняется независимо от возраста.

Каждый новый успешный анализ создаёт неизменяемую строку `image_result_versions`; `image_results` указывает на текущую версию. Оценки политик ссылаются на версию результата, поэтому пересканирование не подменяет прежние находки и инвентарь. Версии, ещё нужные сохраняемой истории, остаются до окончания её срока. В GUI раскрывается список последних 100 сохранённых digest с датами, сроком действия и ссылками на отчёты.

В GUI: **Настройки → Хранение и очистка**. По умолчанию результаты образов хранятся 30 дней, события и история решений — 90, логи — 30, аудит — 90. Допустимы 1–3650 дней. Результат старше срока уже не используется, даже если физическая очистка ещё не дошла до него; следующая загрузка создаст новый скан. Задача `retention` видна на вкладке планировщиков и выполняет ограниченные порции каждые пять минут. За проход удаляется до 1000 просроченных результатов/событий и до 5000 строк логов/аудита; большой накопленный хвост требует нескольких проходов. Кнопка запускает одну порцию немедленно. Выключение автоматической очистки останавливает фоновое удаление, но не продлевает срок актуальности результатов. Кнопка ручной очистки остаётся доступна. В v6 исправлен подсчёт удаления исторических версий и входных попыток: API возвращает `image_versions` и `download_attempts`, и такие удаления корректно устанавливают `changed=true`. Исправление проверено на отдельном PostgreSQL и развёрнуто на тестовом Kubernetes.

История оценок и аудит имеют **собственные** сроки: удаление общего результата образа не означает немедленное удаление всех исторических доказательств. Старые события удаляются только в конечном состоянии, активные задания сохраняются. Удаление строк PostgreSQL освобождает место для повторного использования через autovacuum; размер файла БД не обязан сразу уменьшаться. Данные Trivy DB и её файловый кэш обновляются отдельным планировщиком.

Для локальных двух kind-кластеров: `python benchmarks/nexus-k8s/deploy-ingress.py`. После смены адресов kind затем выполните `python benchmarks/nexus-k8s/recover-nexus-remotes.py`: helper обновляет только три тестовых remoteUrl, truststore и метаданные Nexus; deploy-helper также обновляет `NPM_PROXY_URL`. Холодные Maven/npm-загрузки проверены отдельно от попаданий в кэш — [результаты и повторение](benchmarks/nexus-k8s/INGRESS-DIGEST.md#холодный-путь-nexus--osa-после-смены-адресов). Скрипт проверяет имена тестовых контекстов, использует отдельный секрет, не меняет корпоративный Nexus. Проверки: `ingress-digest-check.py`, `gui-ingress-check.cjs`, `python benchmarks/nexus-k8s/package-ingress-check.py` (повторные Maven/npm-загрузки → UUID Nginx → БД → отчёт); нагрузка — `start-ingress-load.py` и `collect-ingress-run.py`. Контрольные прогоны и успешный миллион полных OCI-загрузок (128 одновременно, 0 ошибок и потерь, p95 260 мс) сохранены в [итоговом отчёте](benchmarks/nexus-k8s/ingress-runs/million-20261119-b/REPORT-RU.md). Проверен один повторяемый digest: это миллион регистраций и применений результата, а не миллион запусков Trivy. [Проверки ротации, Maven/npm и версия стенда](benchmarks/nexus-k8s/INGRESS-DIGEST.md#выпущенная-версия-и-заключительные-проверки).

[Отчёт отказа PostgreSQL, гибели процесса и повторных сканов](benchmarks/nexus-k8s/durability-20261119/REPORT.md): 1000 событий + 1000 логов восстановлены без потерь и дублей; отдельно проверено восстановление трёх событий через Nexus в Kubernetes.

Локальный пилот в режиме наблюдения. Поток артефактов идёт из Maven Central, npm registry или Docker Hub через OSA Proxy в Nexus. Gradle использует тот же Maven-совместимый репозиторий. Для Gradle Plugin Portal нужен отдельный upstream.

[Результаты проверки пилота и приоритетный TODO](TODO.md)

## Запуск

```powershell
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
# Для первого запуска. Если .env уже существует, добавьте OSA_ADMIN_TOKEN в существующий файл.
if (!(Test-Path .env)) { Set-Content -Path .env -Value "OSA_ADMIN_TOKEN=$token" }
docker compose up -d --build
```

- GUI политик и результатов — http://127.0.0.1:18081/
- Proxy — http://127.0.0.1:18080/
- Для входа используйте `OSA_ADMIN_TOKEN` из локального `.env`. API GUI принимает `Authorization: Bearer <token>`. Токен хранится в сессии вкладки до выхода. Маршруты Maven и OCI обслуживают Nexus на отдельном порту.
- PostgreSQL хранит события, историю состояний, инвентарь, находки и редакции политики. GUI применяет текущую редакцию политики к сохранённым результатам.
- Порты опубликованы на loopback. GUI предназначен для локального оператора. Для сетевого размещения нужен аутентифицирующий reverse proxy и TLS. Задайте отдельные credentials PostgreSQL для рабочего размещения.
- Сеть Compose использует подсеть `10.239.107.0/24`. При конфликте задайте `OSA_SUBNET` в `.env`.

## Подключение действующего Nexus за Nginx

```text
CI / разработчики ──HTTPS──► Nginx ──► Nexus ──► OSA Proxy ──► внешние реестры
                                       │          │
                                       │          └─► PostgreSQL ──► воркеры OSV / Trivy
                                       └─► hosted-репозитории и локальный кэш
```

OSA Proxy размещается на исходящем пути **Nexus → внешний реестр**. Nginx остаётся клиентской точкой входа в Nexus. В Nexus настраивается `Remote storage` для выбранных proxy-репозиториев. При переключении состава группы её URL, настройки клиентов и публикация во внутренние hosted-репозитории сохраняются. [Nexus за обратным прокси](https://help.sonatype.com/en/run-behind-a-reverse-proxy.html) · [Параметры репозиториев Nexus](https://help.sonatype.com/en/configurable-repository-fields.html)

### Развёртывание OSA

1. Разверните OSA по разделу [Kubernetes](#kubernetes) в отдельном namespace. Подготовьте постоянные тома PostgreSQL и Trivy, Secret с отдельным паролем БД и токеном GUI. Для пула OCI-воркеров на нескольких узлах используйте общий том Trivy с `ReadWriteMany`. Проверьте готовность подов и состояние баз во вкладке «Планировщики».
2. Выберите адрес OSA, доступный **из процесса Nexus**. Если Nexus в том же Kubernetes-кластере, используйте Service `http://osa-proxy.osa.svc:8080`. Если Nexus на отдельном сервере или в другом кластере, опубликуйте порт артефактов через внутренний HTTPS Ingress или отдельный виртуальный хост Nginx, например `https://osa-upstream.example.internal`. Направьте этот хост на Service `osa-proxy:8080` с сохранением пути и query string, включая `/v2/` и URL-кодирование npm. Разрешите доступ с сети Nexus и проверьте доверие Nexus к сертификату внутреннего CA. Существующий виртуальный хост Nexus обслуживает клиентский трафик, а Service `osa-admin:8081` доступен операторам через отдельный защищённый маршрут или `port-forward`.
3. В `ConfigMap osa-config` задайте `NPM_PROXY_URL` равным полному адресу маршрута npm, доступному Nexus, например `http://osa-proxy.osa.svc:8080/npm` или `https://osa-upstream.example.internal/npm`. OSA помещает этот адрес в `dist.tarball`. После изменения ConfigMap пересоздайте поды, которым передаются эти переменные. Для внешних источников установите `MAVEN_UPSTREAM`, `NPM_UPSTREAM`, `OSV_ENDPOINT` и `NPM_OSV_ENDPOINT` по политике сети. Для пакетной проверки OpenSSF в образах можно отдельно задать `OSV_BATCH_ENDPOINT`, например `https://api.osv.dev/v1/querybatch`. При пустом значении сохраняется прежний адрес `OSV_ENDPOINT` с суффиксом `batch`. Upstream должен вести к источнику артефактов: адрес Nexus, который сам обращается к OSA, создаст цикл.
4. Проверьте исходящий доступ OSA к Maven/npm и Docker Hub, воркеров к OSV и Docker Hub, updater к источникам баз Trivy. Учитывайте хосты перенаправлений при загрузке архивов и слоёв. Через Nexus доступны кэшированные артефакты, а новые загрузки зависят от доступности OSA и upstream. Анализ идёт асинхронно в режиме наблюдения и не задерживает выдачу артефакта до вердикта.

### Настройка Nexus и проверка

#### Готовый виртуальный хост Nginx для двух кластеров

В кластере OSA установите этот файл как `/etc/nginx/conf.d/osa-upstream.conf` отдельного Nginx Deployment. Подключите Secret TLS в `/etc/nginx/tls` и опубликуйте порт 443 через приватный LoadBalancer. DNS-имя `osa-upstream.example.internal` должно разрешаться из кластера Nexus в адрес этого балансировщика. В действующем клиентском Nginx сохраните маршрут `CI → Nexus`.

```nginx
log_format osa_artifacts '$remote_addr [$time_local] "$request_method $uri" $status $body_bytes_sent';

server {
    listen 443 ssl;
    server_name osa-upstream.example.internal;

    ssl_certificate     /etc/nginx/tls/tls.crt;
    ssl_certificate_key /etc/nginx/tls/tls.key;
    ssl_protocols       TLSv1.2 TLSv1.3;
    access_log          /var/log/nginx/access.log osa_artifacts;

    # Замените на фактический egress-адрес Nexus, видимый этому Nginx.
    allow 10.10.20.15/32;
    deny all;

    location / {
        proxy_pass http://osa-proxy.osa.svc.cluster.local:8080;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_connect_timeout 10s;
        proxy_read_timeout 120s;
    }
}
```

Формат access log сохраняет путь и статус без query string. Это убирает из журнала доступа параметры подписи npm-ссылок, сохраняя их в запросе к OSA. Диагностические error logs Nginx регулируются отдельно.

Если балансировщик выполняет SNAT, ограничьте входящий трафик на балансировщике или межсетевом экране по адресу egress Nexus и настройте `allow` по фактическому адресу соединения. Для сохранения оригинального пути npm и `/v2/` используйте `proxy_pass` без URI и без `rewrite`. GUI на порту 8081 публикуется отдельно для операторов. Проверьте файл командой `nginx -t`; из сети Nexus запросите `https://osa-upstream.example.internal/healthz` и установите доверие к CA в JVM Nexus или через настройки доверенных сертификатов Nexus для этих репозиториев. [Документация proxy_pass](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass)

**Результат межкластерного теста, 18 ноября 2026 года.** CI-под обращался по HTTP к клиентскому Nginx 1.28.3 в кластере `osa-nexus-e2e`. Тестовый Nexus OSS 3.76.1 обращался по HTTPS с проверкой сертификата к отдельному Nginx в кластере `osa-cross`. Для стенда приватный вход заменён на NodePort с `externalTrafficPolicy: Local`. При исходной политике NodePort подменял IP, Nginx отвечал `403`, а Nexus возвращал `404`. После сохранения IP egress Nexus прошёл правило `allow`. Конфигурация обоих Nginx прошла `nginx -t`.

| Артефакт | HTTP и целостность | Итог в OSA |
| --- | --- | --- |
| `org.apache.commons:commons-lang3:3.14.0` | 200, 657 952 Б, SHA-1 совпал | Отчёт №1, 1 находка OSV |
| `lodash@4.17.20` | `npm pack`, 200, 316 680 Б, SHA-1 совпал | Отчёт №2, 4 находки OSV |
| `@types/semver@7.5.8` | `npm pack`, 200, 6 418 Б, SHA-1 совпал | Отчёт №3, OSV не вернул находок |

У всех трёх загрузок в PostgreSQL есть `stored → processing → done`. API отчётов GUI вернул инвентарь с PURL и результат анализа. [Схема draw.io](docs/osa-proxy.drawio) · [Интерактивная карта](docs/osa-proxy-map.html)

Для повторной проверки запустите из Linux CI-контейнера с Node.js 22 и npm:

```bash
node benchmarks/nexus-k8s/cross-cluster.cjs https://nexus.example.internal osa-cross-maven osa-cross-npm
```

Тест скачивает Maven JAR и два npm-архива, сверяет SHA-1 и печатает результаты в JSON Lines. Перед `npm pack` он проверяет, что каждый `dist.tarball` ведёт на заданный клиентский Nginx и в нужный репозиторий. Используйте URL клиентского Nginx и тестовые репозитории Nexus с доступом на чтение из CI. При прогоне с заполненным кэшем все три файла скачались повторно, а в PostgreSQL осталось три исходных события.

**Межкластерная проверка OCI.** Создали отдельный Docker proxy в тестовом Nexus с межкластерным HTTPS-адресом OSA в `Remote storage` и `Docker Index → Use proxy registry`. Клиентский Nginx передавал `/v2/` на выделенный Docker-коннектор Nexus. Через этот маршрут проверили SHA-256 индекса Alpine 3.21.3, манифеста Linux/amd64, конфигурации и слоя. Конфигурация и слой заняли 3 642 828 Б. Все девять событий OCI завершились успешно: восемь уникальных сканов и одно повторное обращение с переиспользованием результата. В отчёте №4 для Linux/amd64 зафиксированы 15 компонентов и 100 находок Trivy. Обновлятор опубликовал базы уязвимостей и Java DB в PVC кластера OSA.

Создайте отдельные proxy-репозитории для пилота. В примере Nexus работает в том же кластере. Для внешнего Nexus замените схему и хост на внутренний HTTPS-адрес OSA.

| Репозиторий Nexus | Тип | Remote storage |
| --- | --- | --- |
| `maven-osa` | `maven2 (proxy)` | `http://osa-proxy.osa.svc:8080/maven/` |
| `npm-osa` | `npm (proxy)` | `http://osa-proxy.osa.svc:8080/npm/` |
| `dockerhub-osa` | `docker (proxy)` | `http://osa-proxy.osa.svc:8080/`, Docker Index → **Use proxy registry** |

Для отдельного источника Gradle Plugin Portal используйте маршрут `/repositories/gradle-plugins/maven/` из примера ниже. Для Docker опубликуйте пилотный репозиторий через принятый в вашей версии Nexus способ маршрутизации. Например, отдельный тестовый Docker-хост Nginx может вести на коннектор `dockerhub-osa`. URL в `docker pull` указывает на Nexus, который сам запрашивает `/v2/` у OSA. Для npm создавайте новый proxy-репозиторий: Sonatype предупреждает, что смена Remote Storage у существующего npm proxy может приводить к ошибкам 404 при работе с кэшированными метаданными. [npm в Nexus](https://help.sonatype.com/en/npm-registry.html) · [Docker proxy](https://help.sonatype.com/en/proxy-repository-for-docker.html) · [Маршрутизация Docker через Nginx](https://help.sonatype.com/en/docker-repository-reverse-proxy-strategies.html)

1. Из сети Nexus проверьте разрешение DNS и HTTPS до OSA. Для npm запросите `/npm/lodash/4.17.20` и проверьте, что `dist.tarball` указывает на доступный Nexus адрес OSA.
2. С клиента скачайте через **Nginx → Nexus** артефакт, которого ещё нет в пилотном репозитории. Например, запросите JAR по URL `https://nexus.example.internal/repository/maven-osa/org/apache/commons/commons-lang3/3.14.0/commons-lang3-3.14.0.jar`, выполните `npm pack lodash@4.17.20 --ignore-scripts --registry=https://nexus.example.internal/repository/npm-osa/` и сделайте `docker pull docker-osa.example.internal/library/alpine:3.20` через настроенный пилотный Docker-хост. Используйте действующие способы аутентификации Nexus.
3. В GUI OSA откройте «Сканы» и проверьте координаты Maven и npm, digest образа и историю `stored → processing → done`. Откройте отчёты и проверьте инвентарь, находки и статусы фидов. При повторной загрузке Nexus может ответить из своего кэша, поэтому для проверки новых событий нужен запрос Nexus к upstream. Hosted-репозитории и уже закэшированные артефакты требуют отдельной инвентаризации.
4. После пилота сохраните исходный состав и порядок участников групп, затем заменяйте внешний proxy-репозиторий на его аналог через OSA по одному формату. Проверьте URL групп в CI и загрузку нового артефакта. Для отката верните прежний состав групп или прежний Docker-маршрут Nginx. Сохраните старый репозиторий с его кэшем на время пилота.

## Маршруты Nexus

Создайте отдельные тестовые proxy-репозитории. Для Nexus в Docker подключите его к сети `osa-observe_default`. DNS-имя шлюза в этой сети — `proxy`.

| Формат | Тип | Remote storage |
| --- | --- | --- |
| Maven и Gradle | `maven2 (proxy)` | `http://proxy:8080/maven/` |
| npm | `npm (proxy)` | `http://proxy:8080/npm/` |
| Docker Hub | `docker (proxy)` | `http://proxy:8080/`, Docker Index → Use proxy registry (`indexType: REGISTRY` в API) |

Для OCI нужен клиентский Docker-коннектор Nexus. Maven и Gradle должны указывать на URL репозитория Nexus. Для проверки холодного пути используйте новый репозиторий и загрузите компонент, которого в нём ещё нет. Старый кэш Nexus и прямые обращения к внешним registry проходят мимо наблюдения.

В Kubernetes укажите для npm `http://osa-proxy.osa.svc:8080/npm/`. OSA переписывает `dist.tarball` для стандартных архивов настроенного npm registry, чтобы Nexus запрашивал их через прокси. Тест поддерживает scoped и unscoped пакеты. Источник задаётся `NPM_UPSTREAM`, публичный или внутренний адрес маршрута для Nexus — `NPM_PROXY_URL`. Если он пуст, берётся адрес запроса к прокси. OSA переписывает ссылки с той же схемой, хостом и портом, что у настроенного registry, и сохраняет параметры запроса к архиву. Формат npm-метаданных

Для дополнительных Maven-совместимых источников задайте `OSA_MAVEN_REPOSITORIES` в формате JSON. Например, `{"gradle-plugins":"https://plugins.gradle.org/m2"}` создаёт маршрут `/repositories/gradle-plugins/maven/`. Используйте отдельный маршрут на каждый репозиторий Nexus, который нужно различать в статистике. Вкладка «Репозитории» группирует маршруты по формату и показывает наблюдаемые имена Docker Hub. Счётчик событий OCI учитывает каждый зафиксированный digest платформы.

Локальный прогон на Nexus OSS 3.76.1 подтвердил HTTP 200 для Maven JAR, OCI index, манифеста платформы и слоя. Эта версия Nexus использовалась в изолированном тесте. Для рабочего подключения проверьте маршруты на своей версии Nexus.

## Как выполняется анализ

### Хранение журналов и поведение фидов при сбоях

Для новых оценок политик в `policy_evaluations` сохраняется снимок находок и инвентаря. Повторное сканирование компонента сохраняет прежние основания срабатывания. В API истории поле `evidence_available` показывает наличие снимка. У старых записей без снимка поле равно `false`.

Для просмотра старых журналов передайте `before` с ID последней записи страницы: `/api/logs?before=<uuid>` или `/api/audit?before=<id>`. Каждая страница содержит до 200 записей от новых к старым. Неверный формат курсора возвращает HTTP 400.

PostgreSQL хранит загрузки и состояния в `events` и `states`, результаты и инвентарь в `scans`, редакции правил в `policies`. Новые завершённые события получают отдельную запись `policy_evaluations` с редакцией, числом нарушений и именами сработавших правил. Это касается и переиспользованных результатов. Запись оценки выполняется в той же транзакции, что завершение события. В отчёте доступны текущая оценка и сохранённая история.

`audit_log` через триггеры сохраняет предыдущую и новую запись для настроек, политик, оценок, состояния планировщиков, фидов и масштабирования. `service_logs` принимает сообщения процессов OSA и ошибки HTTP-сервера. Успешные запросы артефактов журналируются с методом, путём и HTTP-статусом. Значения токенов окружения и query string исключаются из сохраняемых сообщений. API `/api/logs` и `/api/audit` возвращают последние 200 записей и требуют токен администратора.

Логи OSA сначала коммитятся в постоянный SQLite WAL и затем доставляются в PostgreSQL с UUID и повторными попытками. Неподтверждённые записи остаются на volume при завершении или аварии процесса. Исчерпание места и потеря самого volume не покрыты этой гарантией. Журналы внешних Nginx, Nexus и Kubernetes требуют отдельного сборщика.

| Источник | Локальное хранение | Обновление и отказ |
| --- | --- | --- |
| OSV для Maven/npm | Ответы по точным координатам в `osv_cache`, TTL 6 часов | Фоновая проверка каждые 5 минут, до 8 просроченных записей экосистемы за проход, использованных за 7 дней. При ошибке повтор фонового обновления записи откладывается на 30 минут. Свежий кэш используется без сети. Просроченный ответ не подменяет успешный анализ, при отказе OSV скан повторяет попытку и может завершиться ошибкой. |
| OpenSSF для Maven/npm | `MAL-*` из тех же ответов OSV | Настройка включается отдельно. Доступность источника зависит от OSV. |
| OpenSSF для компонентов образов | Пакетные ответы OSV по PURL в `osv_cache`, TTL 6 часов | Свежие ответы, включая отсутствие находок, используются без сети. Просроченные записи обновляются при следующем анализе образа. При отказе источника скан получает ошибку. Отдельного фонового обновления PURL-кэша пока нет. |
| Trivy DB и Java DB | Готовые снимки на постоянном PVC | Updater проверяет `NextUpdate` каждые 5 минут. При сбое остаётся прежний снимок. Первая уязвимостная база должна появиться до получения OCI-заданий с включённым Trivy. |

Записи OSV, не использовавшиеся 30 дней, удаляются. Кэш содержит запрошенные пакеты, полный offline-зеркальный набор OSV не загружается. В режиме наблюдения ошибка анализа сохраняется в отчёте, скачивание не ждёт результата. С v24 каждая попытка Maven/npm/PyPI/Go/RubyGems/NuGet/Cargo с включённым применимым фидом заново оценивается по текущему кэшу OSV в PostgreSQL. Свежий кэш не требует внешнего запроса; просроченный обновляется, а при отказе источника анализ завершается ошибкой после штатных повторов. Суточный результат скана больше не скрывает обновления OSV. При обоих выключенных источниках сохраняется локальное переиспользование пустого результата; минутное переиспользование ошибки также сохранено. Для OCI срок действующего результата по digest определяется настройками хранения. [Проверка семи экосистем](benchmarks/nexus-k8s/ingress-runs/package-freshness-v24/REPORT-RU.md).

Артефакт передаётся потоком. Upstream-прокси сохраняет событие в постоянный WAL до последнего блока тела; входной Nginx регистрирует клиентскую попытку перед обращением к Nexus. Фоновая доставка атомарно создаёт `events` и `stored` с защитой UUID от дублей. Воркер захватывает новое задание через `FOR UPDATE SKIP LOCKED`, записывает `processing`, затем `done`. При ошибке или истечении аренды допускаются до трёх попыток. Для образов результат хранится по digest в `image_results`, действует аренда на весь digest; готовый результат даёт отдельный `done` с `reused=true` без запуска Trivy. Пакеты с активными фидами проходят локальную SCA-оценку на каждую попытку, используя свежий ответ OSV из PostgreSQL. При недоступном дисковом журнале успешная загрузка не подтверждается полностью.

- **Maven.** OSV по `groupId:artifactId@version`. Проверяются координаты успешно запрошенных файлов. Совпадения `MAL-*` учитываются как известные вредоносные пакеты. OSV импортирует OpenSSF Malicious Packages. Результат отражает покрытие фидов для экосистемы. Распознаются также дистрибутивы `.tar.gz` и `.tar.bz2`, включая файлы с classifier. Для timestamped SNAPSHOT в отчёте используется базовая версия из пути репозитория. [Maven Repository Layout](https://maven.apache.org/repositories/layout.html) Библиотеки Kotlin/Native `.klib` в Maven-репозиториях проверяются по тем же координатам. [Формат KLIB](https://kotlinlang.org/docs/native-libraries.html) Плагины Jenkins `.hpi` и `.jpi` учитываются при загрузке по Maven-совместимому пути. Для Jenkins Releases добавьте отдельный upstream `https://repo.jenkins-ci.org/releases` через `OSA_MAVEN_REPOSITORIES`. [Форматы плагинов Jenkins](https://www.jenkins.io/doc/book/managing/plugins/)
- **npm.** OSV проверяет точную версию скачанного tarball. Для `@scope/name` сохраняется имя со scope и PURL. В инвентаре отражается скачанная версия. Зависимости учитываются по мере скачивания их собственных tarball. Публикация пакетов и API `npm audit` в маршруте OSA не реализованы.
- **OCI.** Trivy получает образ по digest. Один updater каждые пять минут проверяет сроки действия `db` и `java-db`, скачивает обновления в фоне и атомарно публикует готовые снимки в постоянном томе. OCI-воркеры монтируют том только для чтения и запускают Trivy с `--skip-db-update` и `--skip-java-db-update`. При сбое остаётся предыдущий снимок. До публикации первой базы задания с включённым фидом Trivy ждут в очереди.
- **Политики.** В «Настройки» создаются именованные правила по минимальной тяжести уязвимости, известному ВПО и наличию конкретного ПО. Последнее сравнивает точное имя, Maven-координаты `groupId:artifactId` или PURL из инвентаря. Можно указать точную версию. Правила редактируются, отключаются и удаляются, а каждое сохранение создаёт общую редакцию. Старые настройки порога и ВПО отображаются как отдельные правила. Срабатывания видны в журнале сканов. Ответы прокси остаются в режиме наблюдения.
- **Фиды.** В настройках независимо включаются раздельные настройки OSV для Maven и npm, Trivy DB для уязвимостей образов и OpenSSF через OSV для ВПО. Набор фиксируется при начале каждого анализа. При выключенной Trivy DB инвентарь образа строится через CycloneDX. Статистика показывает дату, исход и число выполненных обращений к каждому источнику.
- **Воркеры.** Во вкладке «Воркеры» задаются максимум от 1 до 8 и автоматический режим. Контроллер учитывает уникальные OCI-сканы в `stored` и `processing`, увеличивает число OCI-подов или Compose-слотов и уменьшает его до одного после 30 секунд простоя. Maven обслуживается независимо. В ручном режиме 0 приостанавливает получение новых OCI-заданий.
- **Отчёты.** Ссылка `/#report-ID` открывает инвентарь, сработавшие политики и внешние карточки находок. Статистика политик пересчитывает последние 1 000 завершённых отчётов по текущей редакции.
- **Здоровье.** Вкладка показывает CPU/RAM прокси, воркеров и обновлятора за последнюю минуту по cgroup v2. Kubernetes Metrics API отдельно показывает текущие метрики подов, включая PostgreSQL, если API доступен.
- **Планировщики.** Видны отдельные задачи Trivy DB, Trivy Java DB и кэшей OSV/OpenSSF для Maven и npm. Для каждой задачи сохраняются состояние, последний старт, завершение, последнее успешное обновление и следующая проверка. Кэш ответов OSV хранится в PostgreSQL шесть часов. Каждые пять минут фоновая задача обновляет до восьми просроченных координат, использованных за последние семь дней. При сбое прежние данные остаются в кэше, новый скан с просроченным ответом пробует обратиться к OSV повторно. Уже сохранённые отчёты сканов отражают результаты предыдущего анализа. Фоновая задача обращается к OSV только при включённых уязвимостях своей экосистемы или включённом OpenSSF. Изменения настроек учитываются на следующей проверке.

Настройте источники через `MAVEN_UPSTREAM` и `NPM_UPSTREAM`. OCI работает с публичным Docker Hub. Nexus передаёт только обращения к upstream. Для охвата содержимого кэша нужна отдельная инвентаризация. Сканирование неизвестного ВПО в содержимом файлов и слоёв отложено.

Архивы расширений Apache NiFi `.nar` учитываются на Maven-маршрутах и проверяются по Maven-координатам самого архива. [Формат NiFi Archive](https://nifi.apache.org/docs/nifi-docs/html/developer-guide#nars)

## Kubernetes

В [k8s.yaml](k8s.yaml) находятся Service для Nexus и администрирования, Deployments proxy и воркеров, PostgreSQL StatefulSet и PVC базы Trivy. Для kind PVC базы Trivy используется в режиме ReadWriteOnce, а OCI-поды и updater работают на одном узле. Для распределения по нескольким узлам нужен общий класс хранения ReadWriteMany. Доступ на запись в кэш получает updater.

1. Соберите образ и загрузите его в доступный кластеру registry. Для kind используйте `docker build --provenance=false -t osa-proxy:local .` и `kind load docker-image osa-proxy:local --name <cluster>`.
2. Создайте namespace и Secret. Ниже команды PowerShell для нового развёртывания. При повторном применении используйте действующий пароль БД.

```powershell
kubectl create namespace osa
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$dbPassword = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$secret = @{
    apiVersion = 'v1'
    kind = 'Secret'
    metadata = @{name = 'osa-secrets'; namespace = 'osa'}
    stringData = @{
        OSA_ADMIN_TOKEN = $token
        POSTGRES_PASSWORD = $dbPassword
        DATABASE_URL = "postgresql://osa:${dbPassword}@osa-postgres:5432/osa"
    }
}
$secret | ConvertTo-Json -Depth 5 | kubectl apply -f -
```

3. Для kind примените `kubectl apply -f k8s.yaml`. Для другого кластера замените четыре ссылки `osa-proxy:local` на опубликованный тег перед применением.
4. Для входа в GUI запустите `kubectl -n osa port-forward svc/osa-admin 18081:8081`. Для постоянного доступа используйте TLS. Если Nexus в кластере, его upstream — `http://osa-proxy.osa.svc:8080/maven/` для Java и `http://osa-proxy.osa.svc:8080/` для Docker.
5. Для CPU/RAM pod установите Metrics Server или другой провайдер Metrics API. Без него вкладка показывает сигналы приложений и доступность PostgreSQL. [Kubernetes Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)

Масштаб, выбранный из GUI, хранится в Kubernetes Deployment. Если манифест управляется GitOps, настройте контроллер игнорировать `spec.replicas` у `osa-image-worker`, либо задавайте число реплик в Git.

## Варианты включения контроля после пилота

Проверена передача причины отказа через отдельный клиентский Nginx в стандартный вывод Maven и npm. Для npm работает подробный JSON-ответ. Для Maven 3.9.16 обычная сборка проекта показывает подробную HTTP/1.1 reason phrase, но зависимости Maven-плагинов могут скрывать текст, а HTTP/2 эту строку не передаёт. Nexus OSS 3.76.1 в контрольном тесте заменил upstream `403` на `404` без причины. [Полный отчёт и сохранённые логи](benchmarks/nexus-k8s/denial-results/REPORT.md)

1. **Аудит загрузок и контроль на продвижении.** Сборки продолжают скачивать как раньше. Отдельный этап CI использует вердикт по digest образа и по точным зависимостям при продвижении в защищённый Nexus hosted-репозиторий. Результат должен оставаться привязан к проверенному содержимому. Если вердикт ещё не готов, ждёт этап продвижения.
2. **Предварительная проверка популярных артефактов.** Плановая загрузка инвентаря и пересчёт политик позволяют заранее получить вердикты. На защищённом маршруте можно отклонять известные нарушения быстрым запросом к кэшу. Для неизвестных компонентов отдельно выбирается аудит либо ожидание.
3. **Строгий допуск в выделенном репозитории.** После проверки на точной версии Nexus можно испытать HTTP `403` для постоянного отказа и протокольный OCI `DENIED`. Временную недоступность проверки отличать от отказа, например HTTP `503` с `Retry-After`. Нужно подтвердить, что Nexus передаёт клиенту и как повторяет запросы. `404` включает семантику отсутствующего артефакта и может попасть в negative cache. Доступ к уже скачанным артефактам требует контроля на другом пути или отдельной процедуры изоляции.

Ссылки — [Sonatype Audit Only](https://help.sonatype.com/en/3-94-0-3-94-3-release-notes.html), [Negative Cache](https://help.sonatype.com/en/configurable-repository-fields.html), [CodeScoring OSA Proxy](https://docs.codescoring.ru/user-guide/osa-proxy/), [OSV API](https://google.github.io/osv.dev/api/), OpenSSF Malicious Packages, [базы Trivy](https://trivy.dev/docs/latest/guide/configuration/db/).

## Нативные исполняемые артефакты Maven

С v7 распознаются также Maven-файлы `.exe` с classifier, например `com.google.protobuf:protoc:3.25.5:linux-x86_64@exe`. Это распространяет регистрацию и анализ Maven-координат через OSV/OpenSSF на используемые сборками нативные инструменты. Запись события и политики работают так же, как для JAR. Суффиксы `.sha1`/`.asc` не создают дополнительные сканы.

На изолированном Nexus проверен настоящий Linux ELF `protoc-3.25.5-linux-x86_64.exe`: две загрузки по 8 852 624 байта, SHA-1 совпал, оба UUID записаны в PostgreSQL, анализ завершён и отчёт открыт в браузере. Анализ по Maven-координатам не исследует содержимое ELF, встроенные библиотеки или неизвестное ВПО. Файл при проверке не исполняется. [Результаты и снимок GUI](benchmarks/nexus-k8s/INGRESS-DIGEST.md#нативный-maven-артефакт-exe--v7).

Повторение: `python benchmarks/nexus-k8s/package-ingress-check.py --native`; браузерная проверка — `node benchmarks/nexus-k8s/gui-ingress-check.cjs --native` при запущенном тестовом CDP/port-forward, как в существующих GUI-тестах.

В GUI v8 завершённый скан без находок явно показывает нулевой результат с напоминанием о покрытии включённых фидов. Нулевой результат не является гарантией отсутствия уязвимостей или ВПО; состояние ошибки и настройки источников отображаются отдельно.

## Фоновое обновление OSV/OpenSSF для компонентов образов

С v9 задача **«OSV / OpenSSF · PURL компонентов образов»** видна в GUI на вкладке планировщиков. Каждые пять минут она обновляет до восьми просроченных PURL-записей, использованных за последние семь дней. Срок свежести — шесть часов. Фоновое обновление сохраняет время последнего фактического использования, поэтому не удерживает заброшенные записи активными.

При недоступности OSV или некорректном ответе прежние данные остаются в PostgreSQL, их срок не продлевается; повторная попытка откладывается на 30 минут, ошибка отражается у планировщика. Выключение OpenSSF останавливает такие запросы. Просроченный ответ не выдаётся как свежий. Эта задача обновляет кэш фида; сохранённые отчёты образов продолжают отражать исходный снимок анализа и живут по настроенному сроку результата digest. [Проверки v9](benchmarks/nexus-k8s/INGRESS-DIGEST.md#фоновое-обновление-purl-кэша--v9).

В v10 на вкладке **«Планировщики» → «Кэш OSV в PostgreSQL»** показаны количества свежих и просроченных ответов Maven/npm/PURL, записи с паузой повторов, активные записи к обновлению, самый старый истёкший срок и ближайшая повторная попытка. Административный `GET /api/feeds/cache` возвращает только агрегаты для текущих настроенных endpoint; URL источников и содержимое ответов не раскрываются. Числа описывают кэш, а не безопасность компонента. «Активных к обновлению» учитывает возраст использования и backoff; фактическое обновление также зависит от включённых фидов.

## Проверка Python-компонентов внутри OCI

На реальном `python:3.13-alpine` (linux/amd64, зафиксированном digest) проверены два полных скачивания через тестовый Nexus: один Trivy-анализ и повторное использование результата. Сохранены 48 компонентов, включая 19 PyPI PURL; их ответы OSV находятся в PostgreSQL, отчёт и кэш проверены в браузере. Отдельно проверено обновление реального PURL из публичного OSV после искусственного истечения срока на тестовом стенде. [Отчёт, границы проверки и повторение](benchmarks/nexus-k8s/ingress-runs/python-purl-20261120-a/REPORT-RU.md). Эта проверка относится к Python внутри образов. Отдельные PyPI wheel/sdist поддержаны через входной Nginx и Nexus в v13, как описано ниже.

`start-ingress-load.py` принимает `--name` и `--digest` для дополнительных OCI-контролей; исходный hello-world остаётся значением по умолчанию.

## Проверенное покрытие компонентов внутри OCI

| Экосистема | Контрольный образ | Компонентов всего / выбранной экосистемы | Приёмка |
|---|---|---|---|
| Python / PyPI | python:3.13-alpine, digest зафиксирован | 48 / 19 | [Отчёт](benchmarks/nexus-k8s/ingress-runs/python-purl-20261120-a/REPORT-RU.md) |
| Ruby / RubyGems | ruby:3.3-alpine, digest зафиксирован | 107 / 86 | [Отчёт](benchmarks/nexus-k8s/ingress-runs/ruby-purl-20261120-a/REPORT-RU.md) |
| Go stdlib / go-binary | golang:1.24-alpine, digest зафиксирован | 37 записей / 20 повторов stdlib, 1 уникальный Go PURL | [Отчёт](benchmarks/nexus-k8s/ingress-runs/go-purl-20261120-a/REPORT-RU.md) |
| PHP / Composer | drupal:11.1.7-php8.3-fpm-alpine, linux/amd64 digest зафиксирован | 115 / 66 Composer PURL, включая 3 компонента тестового fixture в образе | [Отчёт](benchmarks/nexus-k8s/ingress-runs/composer-oci-20261120-a/REPORT-RU.md) |
| Java / Maven JAR внутри OCI | maven:3.9.9-eclipse-temurin-17-alpine, linux/amd64 digest зафиксирован | 139 / 49 Maven PURL, включая maven-core 3.9.9 | [Отчёт](benchmarks/nexus-k8s/ingress-runs/maven-oci-20261120-a/REPORT-RU.md) |
| Ubuntu / DEB внутри OCI | ubuntu:22.04, linux/amd64 digest зафиксирован | 101 / 101 DEB PURL; уязвимости через Trivy, OSV MAL неприменим | [Отчёт](benchmarks/nexus-k8s/ingress-runs/ubuntu-deb-20261120-a/REPORT-RU.md) |
| AlmaLinux / RPM внутри OCI | almalinux:9-minimal, linux/amd64 digest зафиксирован | 102 / 102 RPM PURL; уязвимости через Trivy, OSV MAL неприменим | [Отчёт](benchmarks/nexus-k8s/ingress-runs/almalinux-rpm-20261120-a/REPORT-RU.md) |
| RPM с полными EVR, v28 | almalinux:9, linux/amd64 digest зафиксирован | 159 / 159 RPM PURL; version-release и 13 ненулевых Epoch проверены | [Отчёт](benchmarks/nexus-k8s/ingress-runs/rpm-evr-20261120-a/REPORT-RU.md) |

Во всех контролях проверены полные загрузки через Nexus, один Trivy-анализ и reuse, PostgreSQL и GUI. Свежий OSV PURL-кэш подтверждён для применимых языковых компонентов; для OS-only DEB/RPM неприменимость MAL отмечена явно. Значения относятся к конкретным digest. Отдельные PyPI wheel/sdist и universal RubyGems `.gem` также приняты через Nginx/Nexus. С v29 доступен ограниченный маршрут Composer dist по заранее загруженным привязкам, описанный ниже; полного Packagist-прокси нет.

Для PHP внутри OCI проверен `vendor/composer/installed.json`: Trivy сохраняет пакетные координаты, версии и Target, OSA — PURL и результаты в PostgreSQL. В Drupal найдены **63** компонента основного vendor и ещё **3** из тестового fixture, действительно присутствующего в файловой системе образа. Они не объявляются зависимостями, используемыми работающим приложением. Уязвимости этого контроля — из Trivy; OSV PURL-кэш используется для известных MAL-сигналов, а не для добавления всех vulnerability-advisories в отчёт. Состав PHP вне поддерживаемых манифестов и runtime reachability не установлены. Поддержка файлов описана в [документации Trivy PHP](https://trivy.dev/docs/latest/coverage/language/php/).

Для Java внутри OCI отдельно проверен образ Maven: **49 различных Maven PURL**, свежий OSV-кэш для всех, два полных pull через Nexus, один Trivy и один reuse. В GUI отчёта №3465 видны версии библиотек и две Java-находки из Trivy. Исходный Target здесь — группа `Java`, а не полный путь каждого JAR. Этот результат не подтверждает полный состав JDK, reachability, shaded/nested JAR и все WAR/EAR; standalone Maven-маршрут проверяется отдельно. Поддерживаемые анализаторы описаны в [Trivy Java](https://trivy.dev/docs/latest/coverage/language/java/).

С v25 в новых Trivy JSON-результатах отдельно сохраняются `FilePath` пакета и `PkgPath` находки как `file_path` в PostgreSQL/API. GUI показывает строку **«Файл»** под исходным Target. Эти поля дополняют Target и не подменяют его: если сканер не сообщил путь, сервис его не придумывает. На новом digest Maven 3.9.10 подтверждены пути **50 JAR-компонентов и 2 находок**, два полных pull через Nexus, один Trivy и один reuse. Старый результат Maven 3.9.9 остался без изменений и без повторного сканирования. [Приёмка путей v25](benchmarks/nexus-k8s/ingress-runs/maven-paths-20261120-a/REPORT-RU.md).

С v26 MAL-сигнал OSV для компонента внутри образа сохраняется для **каждого его вхождения** в инвентаре, вместе с доступными Target и `file_path`. Сетевые запросы по-прежнему выполняются по различным PURL: несколько файлов одного компонента не размножают запросы к фиду. Число сырых MAL-записей может вырасти, тогда как число уникальных сочетаний компонента и advisory ID остаётся прежним. Старые digest-результаты автоматически не переписываются. Исправление проверено синтетическим MAL на отдельной PostgreSQL и HTTP-фиде; в рабочий тестовый стенд синтетические находки не добавлялись. [Приёмка v26](benchmarks/nexus-k8s/ingress-runs/mal-occurrences-v26/REPORT-RU.md).

С v27 отчёт образа показывает **«Применимость проверки известного ВПО»**: разные PURL и записи поддерживаемых типов, записи вне этих типов и без PURL. `GET /api/reports/ID` возвращает тот же блок `image_malware_eligibility` с настройкой OpenSSF из сохранённого скана. Это расчёт применимости по инвентарю и текущим поддерживаемым типам сервиса, а не журнал успешных сетевых запросов. Для образа только с Ubuntu DEB все 101 пакета проверены Trivy на уязвимости, но применимых OSV/OpenSSF MAL PURL — 0. В этом случае счётчик проверок OpenSSF не увеличивается. Для прежнего Maven-образа показаны 50 применимых Maven PURL и 90 OS-записей вне MAL-проверки. Отдельный APT/DEB-прокси не добавлялся. [Приёмка v27](benchmarks/nexus-k8s/ingress-runs/ubuntu-deb-20261120-a/REPORT-RU.md).

На v27 принят RPM внутри AlmaLinux OCI: **102 RPM-компонента**, два полных pull через Nexus, один Trivy и один reuse, PostgreSQL и GUI №3485. В этом историческом результате колонка inventory.version содержит базовую Version, а version-release/архитектура доступны в PURL. [Приёмка v27](benchmarks/nexus-k8s/ingress-runs/almalinux-rpm-20261120-a/REPORT-RU.md).

С **v28** новые RPM JSON-результаты сохраняют в `version` полную EVR-строку `[Epoch:]Version[-Release]`, например `1:1.12.20-10.el9`. Исходные `base_version`, `release`, `epoch` и доступная `arch` сохраняются отдельно; отсутствующий Epoch считается нулевым по правилам RPM, нулевой префикс в version опускается. GUI показывает эту полную версию, точная software-политика сравнивает с ней строку. Версия без release больше не означает все RPM-сборки этого upstream-релиза; для всех версий оставьте поле версии пустым. Диапазоны и сравнение rpmvercmp не добавлялись.

Приёмка v28: **159 RPM-пакетов**, включая **13 ненулевых Epoch**, PostgreSQL/API, точные политики и GUI №3493, один Trivy + один reuse нового digest. Прежний digest v27 не пересканирован и не переписан. Для точного выбора старого кэшированного компонента можно использовать **полный PURL** в поле ПО, оставив версию пустой; этот путь проверен без изменения рабочих политик. Самостоятельный YUM/RPM-прокси не добавлен. [EVR-проверка v28](benchmarks/nexus-k8s/ingress-runs/rpm-evr-20261120-a/REPORT-RU.md).

Универсальная сверка выполняется `oci-inventory-check.py --run RUN --name NAME --digest SHA256 --purl-type TYPE`; browser-harness принимает `--oci-run RUN` и проверяет сохранённый inventory-evidence.json. Допустимые PURL-типы определяют выбор теста; их перечисление в CLI не означает сквозную приёмку каждого типа.

Для Go-контроля отдельно зафиксирована кратность: 954 строки findings соответствуют 118 сочетаниям ID/компонент/версия/тип/источник и 83 различным ID. Приёмочный `oci-inventory-check.py` теперь показывает и сырые, и уникальные количества. В v11 продуктовые отчёты сохраняют Trivy Target для новых результатов и явно показывают исходные/уникальные количества; исторические результаты ради нормализации не переписываются. Standalone Go modules добавлены в v16 через входной Nginx и Go proxy repository Nexus; прямой контентный GOPROXY внутри OSA не реализован.

## Места обнаружения и повторения в отчётах

С v11 новые Trivy JSON-результаты сохраняют `Target` у компонентов и находок. В GUI видны пути/контекст обнаружения, сырые и уникальные количества. Например, одна версия stdlib может присутствовать в нескольких Go-бинарниках: записи сохраняются раздельно, а уникальный компонент считается один раз. Уникальность находки определяется ID, типом, компонентом, версией и источником; ID-алиасы не объединяются.

Старые результаты показывают неизвестный Target, их доказательства и UUID не переписываются. Данные CycloneDX-only и источники без Target также остаются без выдуманных путей. Сработки политик и глобальная статистика продолжают использовать исходные записи; новые уникальные показатели добавлены в отчёт. [Приёмка новых и исторических результатов](benchmarks/nexus-k8s/ingress-runs/go-targets-20261120-a/REPORT-RU.md).

## Уникальные показатели общей статистики

С v12 вкладка «Статистика» отдельно показывает исходные finding-записи, уникальные сочетания ID/тип/компонент/версия/источник по группам тяжести и различные ID по типу находки. Совпадения одного компонента в нескольких Target или образах входят в уникальное сочетание один раз внутри группы тяжести. При разных severity одного сочетания в разных сохранённых результатах оно может входить в несколько групп; ID-алиасы не объединяются.

Новые категории API `/api/statistics`: `findings_unique` и `advisory_ids`. Прежняя категория `findings`, счётчики политик и исходные доказательства сохранены. Top-10 по-прежнему ранжирует записи, что явно указано в заголовке. Показатели строятся по текущим сохранённым строкам scans, а не по всем историческим событиям. [Приёмка](benchmarks/nexus-k8s/INGRESS-DIGEST.md#общая-статистика-кратности--v12).

## PyPI wheel и sdist через существующий Nexus — v13

Добавлена поддержка отдельных PyPI-пакетов в режиме наблюдения:

```text
pip → входной Nginx → Nexus PyPI proxy → PyPI
          └→ OSA durable registration → PostgreSQL → пакетный воркер
                                                └→ OSV/OpenSSF → политика → GUI
```

Nexus обслуживает Simple API, метаданные и wheel/sdist; OSA регистрирует GET артефактов перед Nexus, включая попадания в его кэш. Поддержаны `.whl`, `.tar.gz` и `.zip` sdist. Координаты нормализуются готовым [packaging.utils](https://packaging.pypa.io/en/stable/utils.html), версия зависимости зафиксирована 26.3. Метаданные/HEAD не считаются отдельными компонентами. Состав архивов и неизвестное ВПО не проверяются; прямого OSA content-route `/pypi/` в этой схеме нет.

В [готовом Nginx-шаблоне](deploy/nginx-osa-ingress.conf.template) добавлены три map для примера `osa-cross-pypi`: kind `pypi`, source `https://pypi.org`, repository `osa-cross-pypi`. Для другого имени существующего репозитория адаптируйте все три map. Отдельный входной токен, TLS и постоянный WAL используются как для Maven/npm. В v14 добавлены OSA_INGRESS_REPOSITORIES и обнаружение по событиям для произвольных имён; это инвентаризация, маршруты Nginx настраиваются отдельно.

В настройках выбирается новый фид **OSV · уязвимости PyPI**; OpenSSF MAL-версии фильтруются из ответа OSV. `PYPI_OSV_ENDPOINT` поддержан в Compose и Kubernetes, по умолчанию `https://api.osv.dev/v1/query`. Кэш PostgreSQL — шесть часов, фоновая задача `osv-pypi` — до восьми активных просроченных записей раз в пять минут. При отказе свежий кэш используется до истечения срока, просроченный не становится чистым результатом; после штатных повторов виден error. История прежних оценок сохраняется.

Миграция добавляет kind=pypi, ключ фида и marker `pypi_migration`; прежнее выключенное значение фида не переопределяется. Пакетный `osa-maven-worker` теперь обслуживает Maven, npm и PyPI. Скрипт развёртывания ожидает обновления API и всех воркеров перед включением новых входных маршрутов.

[Холодная приёмка](benchmarks/nexus-k8s/ingress-runs/pypi-20261120-a/REPORT-RU.md): штатный pip download requests 2.31.0, wheel и sdist через тестовый Nexus; три регистрации PostgreSQL, SHA-256 совпали, шесть находок OSV и отчёт проверены в GUI. Проверены отказы фида на отдельной БД, Maven/npm 6/6 и OCI 2/2 с reuse без нового Trivy. Данные относятся к снимку фидов при тесте. [Редактируемая схема](docs/osa-proxy.drawio) дополнена страницей «PyPI · Nginx + Nexus».
# Учёт существующих репозиториев входного Nexus

В v21 формы политик, фидов и хранения на вкладке «Настройки» открываются без ожидания тяжёлых счётчиков. Для статистики входных попыток и последних 30 записей раскройте **«Регистрация перед Nexus → Статистика и последние загрузки»**. При временной ошибке этого запроса формы остаются доступны; в блоке есть повторение загрузки. Повторное раскрытие обновляет статистику с учётом серверного кэша. Это изменение интерфейса, а не обещание быстрого SQL или доступности настроек при полном отказе БД. [Браузерная проверка задержки/503 и восстановления](benchmarks/nexus-k8s/ingress-runs/functional/settings-isolation-REPORT.md).

В v20 обе таблицы вкладки «Репозитории» строятся из одного точного PostgreSQL-среза и кэшируются на 30 секунд в процессе API. В интерфейсе показаны время среза и TTL; при обновлении до истечения TTL возможна выдача того же среза. API добавляет `counts_as_of` и `cache_ttl_seconds`, даты выдаются как ISO 8601. На 2,96 млн событий первое чтение после rollout заняло 2,921 с, повторные — около 1 мс; до изменения наблюдался HTTP 504 через 15 с. Это замер стенда, не SLA. [Проверка точности и ограничения](benchmarks/nexus-k8s/ingress-runs/functional/repository-snapshot-REPORT.md).

### Composer dist по зафиксированным привязкам — пилот v29

**Анализ только заранее настроенных GitHub dist-архивов.** Это не полный Composer/Packagist registry: OSA не выдаёт `packages.json`/P2 и не обнаруживает новые версии автоматически. С v30 корректные поддерживаемые dist-пути без привязки регистрируются как попытки с `composer_binding_missing`, но не анализируются; Nexus продолжает их выдачу в режиме наблюдения. На вкладке «Без координат» видны URI, UUID и причина. Привязка удостоверяет координаты для SCA, а не разрешает пакет политикой безопасности.

Для тестового репозитория `osa-cross-composer` используется **Nexus raw proxy**, remote `[внешняя ссылка удалена] В трёх map [Nginx-шаблона](deploy/nginx-osa-ingress.conf.template) указаны kind `composer`, source `[внешняя ссылка удалена] и имя репозитория. Имена/версии берутся из доверенного каталога, **не угадываются по commit hash** и не принимаются из клиентского параметра версии.

`OSA_COMPOSER_DIST_BINDINGS` — JSON-список точных `path/package/version`. Контрольный пример из Packagist (старая уязвимая версия **только для теста находок**):

```json
[{"path":"symfony/process/legacy.zip/75ad33d9b6f25325ebc396d68ad86fd74bcfbb06","package":"symfony/process","version":"4.4.0"}]
```

Каталог задаётся при развёртывании OSA; snapshot и его изменения сохраняются в PostgreSQL settings/audit. Дубли путей, неподдержанные имена/версии и traversal отвергаются. Поддержаны публичные GitHub `legacy.zip/<40-hex commit>` и записанная в каталоге SemVer-версия; dev-ветки, иные dist-провайдеры и приватная авторизация требуют отдельной реализации.

Порядок подключения: проверить опубликованные метаданные имени/версии и dist.reference → загрузить привязки в OSA → дождаться готовности всех новых pod → опубликовать клиентам метаданные с dist.url через входной Nginx. Обычный URL из Packagist иначе ведёт прямо на GitHub. На стенде использован стандартный Composer `package` repository с сохранённым `require`, переписанным dist.url и отключённым Packagist, чтобы весь тестовый архив шёл через Nexus. [Формат package repositories](https://getcomposer.org/doc/05-repositories.md#package).

Для локального стенда `deploy-ingress.py` принимает `OSA_TEST_COMPOSER_BINDINGS_FILE` (путь к списку выше). Helper меняет только test ConfigMap, добавляет checksum-аннотацию для перезапуска pod при изменении каталога даже с тем же образом и ждёт rollout перед включением входа. В собственном развёртывании после изменения ConfigMap требуется согласованно перезапустить читающие его pod; метаданные новых dist публикуйте после готовности.

OSV использует ecosystem `Packagist`, фид `osv_composer`, `COMPOSER_OSV_ENDPOINT`; переключатель и планировщик `osv-composer` видны в GUI. Кэш PostgreSQL — 6 часов, фоновое обновление ограниченными порциями каждые 5 минут; при отказе источника свежий ответ применяется, просроченный не становится чистым анализом. Содержимое ZIP в этом маршруте не проверяется на новое ВПО и его SHA-256 не валидируется сервисом на каждом запросе.

Приёмка: **Composer 2.8.8** скачал `symfony/process 4.4.0` через тестовый Nexus; вместе с двумя проверочными GET все **3/3** загрузки записаны в PostgreSQL, OSV дал 2 finding-записи, PURL и GUI №3496 / группа PHP проверены. SHA-256 публичного ZIP, Nexus и кэша клиента совпал. Скрипты/плагины/автозагрузка отключены, PHP-библиотека не исполнялась; требования платформы проигнорированы только ради теста скачивания, совместимость приложения не заявляется. [Отчёт и границы](benchmarks/nexus-k8s/ingress-runs/composer-dist-20261120-a/REPORT-RU.md).

### Cargo / crates.io через Nexus raw proxy — v23

Проверен отдельный путь `.crate`: входной Nginx → тестовый Nexus → долговечная регистрация OSA → PostgreSQL → OSV `crates.io` → GUI. Текущий Nexus OSS 3.76.1 не предоставляет Cargo API; стенд использует два **raw proxy**, не выдавая их за нативный Cargo-репозиторий:

| Имя на тестовом стенде | Remote | Назначение |
| --- | --- | --- |
| `osa-cross-cargo-index` | `https://index.crates.io/` | Sparse index, метаданные не создают сканы |
| `osa-cross-cargo` | `https://static.crates.io/crates/` | `NAME/NAME-VERSION.crate`, регистрируется как `cargo` |

В [шаблоне Nginx](deploy/nginx-osa-ingress.conf.template) есть три map для содержимого и отдельный `config.json` sparse index. Его `dl` указывает на **тот же входной Nginx**, иначе Cargo скачает архив напрямую с публичного CDN в обход регистрации. Используется документированный [Cargo registry index](https://doc.rust-lang.org/cargo/reference/registry-index.html). В этом примере зеркало анонимное, `auth-required: false`, публикация не поддерживается. Для закрытого контура нужны отдельная проверка авторизации, доверенного hostname и TLS; этот тест не подтверждает работу приватного registry.

Пример `.cargo/config.toml` для тестового клиента (подставьте адрес входного Nginx, доступный клиенту):

```toml
[source.crates-io]
replace-with = "osa-nexus"
[source.osa-nexus]
registry = "sparse+http://NGINX:31550/repository/osa-cross-cargo-index/"
```

Поддержаны имена crates.io и SemVer с prerelease/build metadata в указанном пути архивов. Фид `osv_cargo` и OpenSSF MAL-сигналы через OSV переключаются в GUI; `CARGO_OSV_ENDPOINT` задаёт endpoint. Кэш ответов в PostgreSQL — 6 часов, фоновый планировщик `osv-cargo` каждые 5 минут обновляет ограниченную порцию просроченных записей. Свежий кэш допускается при отказе источника, просроченный ответ при недоступном фиде не превращается в чистый анализ. Поиск нового ВПО в исходном коде и компиляция crates не выполняются.

Приёмка: стандартный **Cargo 1.90 `fetch`**, target `x86_64-unknown-linux-musl`, временный проект и CARGO_HOME, без build/run. Загружены `time 0.1.44` и `libc 0.2.191`; все загрузки зарегистрированы и проанализированы. Для time дополнительно проверены публичный SHA-256, checksum sparse index, Cargo.toml, повторная загрузка, отчёт и группа Rust в GUI. [Результаты и ограничения](benchmarks/nexus-k8s/ingress-runs/cargo-20261120-a/REPORT-RU.md). Нативный Cargo Nexus, альтернативные registry и другие target требуют отдельной приёмки.

### NuGet V3 через существующий Nexus — v19

С v22 также поддержаны NuGet V2 component-content URL, в том числе используемый Nexus `ID/VERSION`. Для существующего V2-репозитория добавьте его имя в три map: kind `nuget`, source — фактический remote, repository — имя Nexus. Готовый пример `osa-cross-nuget-v2` использует `https://www.nuget.org/api/v2`; protocol V2 задаётся в Nexus и клиентском NuGet.Config (`protocolVersion="2"`, source без `index.json`). Atom `content/@src` должен оставаться на входном Nginx: внешний URL пакета обойдёт OSA. Метаданные не создают компонентных сканов. [Сквозная приёмка V2, БД и GUI](benchmarks/nexus-k8s/ingress-runs/nuget-v2-20261120-a/REPORT-RU.md). Это совместимость со старым протоколом; [NuGet.org рекомендует V3](https://learn.microsoft.com/en-us/nuget/nuget-org/overview-nuget-org) для новых подключений.

Настройте NuGet V3 proxy repository с remote `https://api.nuget.org/v3/index.json`. В трёх картах входного Nginx укажите фактическое имя репозитория: kind `nuget`, source — этот remote, repository — имя Nexus. Тестовый шаблон содержит `osa-cross-nuget`. Для инвентаризации OSA_INGRESS_REPOSITORIES поддерживает `kind: nuget`.

Пример NuGet.Config в проекте:

```xml
<configuration>
  <packageSources>
    <clear />
    <add key="corporate-nexus"
         value="https://nexus.example.org/repository/nuget-proxy/index.json"
         protocolVersion="3" />
  </packageSources>
</configuration>
```

Используйте фактический service index Nexus. Его `PackageBaseAddress` должен вести обратно на входной Nginx с правильными scheme/host; прямой внешний URL пакета обойдёт регистрацию OSA. Другие источники/fallback в клиентском config также могут обойти этот путь. В рабочем контуре используйте доверенный TLS; HTTP в тестах относится только к локальному стенду.

Поддержаны `.nupkg` через `v3-flatcontainer` и Nexus `v3/content/INDEX/...`, а с v22 — описанные выше V2 content URL. Индексы, `.nuspec` и `.snupkg` не создают этот компонентный скан. ID нормализуются в lowercase, версии — по поддержанным правилам NuGet; SCA использует OSV NuGet и доступные MAL-сигналы OSV/OpenSSF. Фид `osv_nuget`, `NUGET_OSV_ENDPOINT`, планировщик `osv-nuget`, кэш/переключатели доступны в GUI. Symbols, IL/reachability и поиск нового ВПО в содержимом не внедрялись.

На стенде проверены публичный SHA/.nuspec, UUID/БД, OSV и GUI; подписанный Microsoft NuGet CLI подтвердил сквозную загрузку. [Отчёт, клиентские доказательства и ограничения](benchmarks/nexus-k8s/ingress-runs/nuget-20261120-a/REPORT-RU.md).

### Universal RubyGems через Nexus — v17

В v18 исключено ошибочное определение координат у хвостов вроде `foo-1.0-java-17.gem`: они не превращаются в фиктивный компонент `foo-1.0-java@17`. Неоднозначные имена пропускаются анализатором, а не объявляются безопасными. Это может исключать и редкие универсальные имена с похожей структурой; для расширения нужен разбор метаданных. [Проверка и ограничения](benchmarks/nexus-k8s/ingress-runs/functional/gem-ambiguity-REPORT.md).

Создайте RubyGems proxy repository с remote `https://rubygems.org`. Добавьте его фактическое имя в три карты входного Nginx: kind `gem`, source `https://rubygems.org`, repository — имя Nexus. Тестовый шаблон использует `osa-cross-gem`. Для инвентаризации OSA_INGRESS_REPOSITORIES поддерживает `kind: gem`.

```sh
gem fetch rack --version 2.2.3 --clear-sources --source https://nexus.example.org/repository/rubygems-proxy --platform ruby
```

Это приёмочная старая версия. Поддержаны универсальные `gems/NAME-VERSION.gem`; native/platform-варианты ещё не входят в подтверждённое покрытие. Nexus предоставляет индексы/gemspec/файлы, OSA проверяет координаты через OSV RubyGems и известные OpenSSF/MAL-сигналы. Фид `osv_gem`, настройка endpoint `GEM_OSV_ENDPOINT`, планировщик `osv-gem`; фид и состояние кэша доступны в GUI. Поиск нового ВПО в содержимом не реализован.

Холодный `specs.4.8.gz` на тестовом Nexus превысил обычный таймаут. В шаблоне для трёх bulk-index путей только этого репозитория задан `proxy_read_timeout 180s`; при переименовании адаптируйте regex. Для медленного индекса клиенту может понадобиться `http_timeout: 180` в отдельном gemrc. Повторный gem fetch прошёл с прогретым индексом; полностью холодный индекс после изменения таймаутов отдельно не перепроверен. [Отчёт, доказательства и ограничения](benchmarks/nexus-k8s/ingress-runs/gem-20261120-a/REPORT-RU.md).

### Go modules через существующий Nexus — v16

Для Go proxy repository (`remoteUrl=https://proxy.golang.org`) добавьте его имя в три карты Nginx: kind `go`, source `https://proxy.golang.org`, repository — фактическое имя. Готовый тестовый шаблон содержит `osa-cross-go`. Пример клиента:

```sh
GOPROXY=https://nexus.example.org/repository/go-proxy GOTOOLCHAIN=local go mod download golang.org/x/text@v0.3.7
```

GOSUMDB остаётся включённым; маршрут и доступность SumDB настраиваются отдельно. Сертификат корпоративного Nginx должен быть доверенным Go-клиенту. В примере намеренно старая версия для приёмки находок, не рекомендация зависимости.

Nexus предоставляет метаданные и ZIP; только ZIP создаёт компонентный скан OSA. Разбираются module path, `!`-escape и версия. Уязвимости — OSV ecosystem `Go`, известные MAL — через OpenSSF/OSV, отдельный переключатель фида `osv_go` и `GO_OSV_ENDPOINT`. В PostgreSQL сохраняется кэш с тем же сроком и фоновой политикой обновления, что у остальных пакетных экосистем; планировщик `osv-go` проверяет его каждые пять минут. Для описания репозитория в OSA_INGRESS_REPOSITORIES используйте `kind: go`.

Штатный Go-клиент, архивы, UUID/БД, публичный OSV и GUI проверены на изолированном Nexus. Это координатный SCA, без govulncheck и анализа достижимости. [Отчёт и ограничения](benchmarks/nexus-k8s/ingress-runs/go-module-20261120-a/REPORT-RU.md). Правила Go proxy: [официальная спецификация](https://go.dev/ref/mod#goproxy-protocol).

На стенде v15 ускорен экран настроек после миллионных прогонов: точные счётчики регистраций вычисляются одним совместным запросом и переиспользуются 30 секунд в процессе API; GUI показывает время среза. Последние 30 событий читаются заново при каждом запросе. Добавлен покрывающий индекс PostgreSQL `download_attempts_summary`. Это оптимизация чтения; запись событий, UUID и результаты сканов не меняются. При рестарте API первый запрос пересчитывает счётчики. Проверка на 2 965 557 регистрациях: раньше наблюдался HTTP 504 через 15 секунд, после изменения первый запрос занял 0,580 с, повторные 0,001–0,002 с. Это замер тестового стенда, не SLA.

Для уже большой БД индекс лучше создать до перезапуска OSA отдельной командой PostgreSQL, вне транзакции: `CREATE INDEX CONCURRENTLY IF NOT EXISTS download_attempts_summary ON download_attempts(resolved) INCLUDE(error);`. В чистой установке его создаёт schema.sql. При обычной миграции schema.sql создание недостающего индекса может ожидать/блокировать записи; входной durable-журнал продолжает требовать свободного места. Дополнительный индекс увеличивает стоимость записи и объём БД; новый миллионный нагрузочный тест после этой оптимизации не выполнялся.

В исходниках добавлен `OSA_INGRESS_REPOSITORIES`: JSON-список описаний существующих репозиториев для вкладки «Репозитории». Например, для ConfigMap:

```yaml
OSA_INGRESS_REPOSITORIES: >-
  [{"name":"maven-proxy","kind":"maven","source":"https://repo.maven.apache.org"},
   {"name":"python-proxy","kind":"pypi","source":"https://pypi.org"}]
```

Типы: `maven`, `npm`, `pypi`, `go`, `gem`, `nuget`, `image`. Необязательный `path` задаёт отображаемый путь входа; по умолчанию `/repository/NAME/`, для OCI — `/v2/`. Это описание для инвентаризации: оно не создаёт репозиторий Nexus и не меняет маршрутизацию Nginx. Соответствующие ingress maps настраиваются отдельно по разделу интеграции.

Репозитории также обнаруживаются по сохранённым событиям. Группировка учитывает имя, экосистему и узел источника; одинаковые имена Maven/npm не смешиваются. У источника отображается только схема и узел: логин, пароль, путь, query и fragment скрыты. Если путь входа неизвестен, интерфейс показывает прочерк. «События» — число зарегистрированных наблюдений, а не число успешных HTTP-ответов. Описанные репозитории видны даже без событий. Основание строки: маршрут OSA, описание входа, события.

Проверено на отдельной PostgreSQL через административный HTTP API: раздельные счётчики типов, объединение наблюдений одного узла, скрытие секретов, пустые/обнаруженные репозитории, валидация конфигурации и HTTP 401. Проверка: `benchmarks/nexus-k8s/repository-inventory-check.py`. Доработка развёрнута на изолированном стенде v14. В браузере проверены фактические Maven/npm/PyPI/OCI репозитории, основание строк и настроенный PyPI; [доказательства](benchmarks/nexus-k8s/ingress-runs/gui-repositories-v14/result.json). В Compose и корпоративном контуре обновление не выполнялось.



### Node.js/npm inside OCI: validated coverage

The isolated v15 stand processed two complete pulls of the pinned Node 20.19.0 Alpine image: one Trivy execution and one digest reuse. Inventory includes 204 npm records / 193 distinct PURLs, with fresh public OSV cache entries in PostgreSQL and policy evidence for both attempts. Report 3387 and npm PURLs were verified in the browser. No standalone package route was added. [Acceptance report and scope](benchmarks/nexus-k8s/ingress-runs/node-purl-20261120-a/REPORT-RU.md).
