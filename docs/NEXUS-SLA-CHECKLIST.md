# SLA Nexus: проблемы, проверки и результаты

Обновлено: 23 ноября 2026. Корпоративный Nexus не изменяется. Все fault-тесты — только на изолированном стенде. Это рабочий TODO с доказательствами, не декларация production-ready.

## Приоритет P0 — доступность

- [x] P0.1 Проверить синхронную зависимость входного Nginx от Anub'arak.
  - Результат: в deploy/nginx-osa-ingress.conf.template используется auth_request перед proxy_pass в Nexus; error_page/fallback отсутствует. Connect timeout 5s, read timeout 15s. Вывод по конфигурации: Anub'arak может блокировать скачивание даже при работающем Nexus. Fault-тест ещё требуется.
- [x] P0.2 Воспроизвести отказ/зависание/500/503/TLS failure регистрации Anub'arak настоящими запросами через Nginx. Зафиксировать статус и задержку.
- [ ] P0.3 Подготовить availability-first режим: Nexus не должен синхронно ждать Anub'arak. Предпочтительно локальный журнал Nginx + независимая доставка в Anub'arak. При перегрузке/потере журнала явно учитывать пропуски, не объявлять полный аудит.
- [ ] P0.4 Проверить второй путь зависимости: Nexus remote upstream через Anub'arak. При отказе Anub'arak холодный cache miss может перестать работать, даже если входной Nginx обходит регистрацию. Нужен проверенный прямой upstream/bypass или исключение Anub'arak из data plane.
- [ ] P0.5 Проверить fallback сохранения method/path/query/Authorization/Range и Docker token/service index. Не подменять 401/403 Nexus успешным ответом.
- [ ] P0.6 Убедиться, что fallback не повторяет upload/POST/PUT и не выдаёт частичный артефакт как успешный. SHA и HTTP status обязательны.

## Приоритет P1 — отказы и ресурсы

- [ ] Anub'arak process down / refused connection / reset mid-response.
- [ ] Anub'arak зависает до headers / после headers / при записи WAL.
- [ ] Потеря сети между кластерами, DNS, TLS/CA/expiry.
- [ ] PostgreSQL down/slow/pool exhausted: существующий proxy WAL и холодный startup проверить отдельно.
- [ ] Feeds недоступны/медленны/дают ошибку/битый ответ: скачивание независимо, scan не считается clean при неполном результате.
- [ ] Trivy завис/ошибка/OOM/не хватает cache DB: ограниченные таймауты, retry, отсутствие влияния на Nexus.
- [ ] Очередь переполнена / WAL volume full/read-only / completion shipper down: явный degraded monitoring, отсутствие скрытых потерь.
- [ ] CPU/RAM/IO exhaustion Anub'arak не забирает ресурсы Nexus; requests/limits и отдельные узлы/кластеры проверить.
- [ ] Nginx single point of failure, reload/DNS refresh/upstream failover: отдельная HA-приёмка, Anub'arak bypass не решает отказ самого Nexus/Nginx.

## Критерии приёмки

До production нужны согласованные численные SLO: допустимые дополнительные p95/p99, timeout и error budget. Пока не заданы — нельзя объявить SLA соблюдённым.

Для каждой fault-пробы: время, конфигурация/образ, исходный Nexus baseline, fault, HTTP статусы, SHA байт, p50/p95/p99/max, root cause, журнал и восстановление. Warm cache и cold miss проверяются отдельно. Maven/npm/OCI, HEAD/Range и аутентификация — отдельно. Нет обещания «доступен всегда».

## Сопутствующие задачи и фиксация

- [x] Общая автоматическая регрессия текущего Docker build: 21 изолированная PG-проверка прошла после исправления fixture admin token в runner; 4 parser/process проверки и static checks прошли. Это не SLA fault-тесты.
- [x] Добавить SLA-набор в tests и CI с отдельным безопасным fault stand.
- [ ] Оформить логические commits и push только после прохождения относящихся к изменениям проверок. Сейчас push не выполнен: выявлен P0 availability risk.
- [ ] Настроить аварийный runbook bypass/rollback, метрики bypass/missed audit, alert и периодическую drill-проверку.

## Журнал результатов

23.11.2026: начата SLA-проверка. P0.1 подтверждён чтением конфигурации, а не выполненным отказом. Production не менялась. Следующее действие: P0.2 — исполняемый fault-тест Nginx.

23.11.2026 — P0.2: настоящий Nginx на изолированном stand, Nexus заменён HTTP-fixture. Baseline 200/SHA совпал. Синхронная auth_request: Anub'arak 503 → клиент500 (1,03мс); Anub'arak timeout →500 (200,9мс при тестовом read_timeout200ms); connection refused →500 (0,55мс). Прямая ветка без Anub'arak: 200 и правильный SHA во всех трёх именованных сценариях, 0,67–1,06мс. Это одиночные запросы, не p95/p99 и не замер production-таймаутов 5/15s. Доказательства: test-results/nexus-sla-fault-a/result.json, nginx.log, tests/nexus_sla_faults.py. Свои контейнеры удалены.

23.11.2026 — P0.3 начато: подготовлен отдельный deploy/nginx-nexus-availability.conf.template без синхронного Anub'arak. Это draft альтернативы, не применённый конфиг. Лог best-effort buffer/flush=1s, без query/Authorization; полной долговечной доставки в Anub'arak здесь пока нет. Исходный strict template не заменён. Нужны проверка шаблона реальным Nginx и auth/range/query/upload/Docker сценарии. Это выбор доступности ценой возможного пробела аудита, который должен отражаться метриками, а не называться полным SCA-контролем.

Отдельный риск P0.4 остаётся: если remote URL Nexus направлен на Anub'arak, прямая ветка перед Nexus не спасает cold cache miss. Сканы/фиды находятся в фоне, но data-plane регистрация и upstream proxy всё ещё могут быть зависимостью.

23.11.2026 — P0.3 draft проверен настоящим Nginx: tests/nexus_sla_faults.py --availability-template загрузил deploy/nginx-nexus-availability.conf.template (порты изменены только для fixture). На package и Docker entrance сохранены 200/SHA и 401/403/WWW-Authenticate; query/Authorization, Range206/Content-Range, HEAD/Content-Length и POST201 с однократной выдачей проверены. Дополнительных обращений к Anub'arak = 0. Доказательства: test-results/nexus-sla-availability-a/result.json. Это не реальный Nexus/token/cold-cache и не полный SLO-тест.

P0.5/P0.6 частично выполнены на fixture. P0.4 остаётся открытым. Вариант availability-first НЕ отправляет журнал в Anub'arak сам по себе: shipper/доставка/metrics backlog ещё нужны. Buffer flush1s допускает потерю последнего буфера при аварии, локальный filesystem stall может повлиять на сам Nginx. Нельзя одновременно объявить нулевую зависимость от журнала и гарантированный синхронный durable audit без оговорок.

Рекомендованный целевой режим для критичного Nexus: существующий HA ingress/балансировщик и Nexus остаются data plane; Anub'arak получает наблюдения асинхронно. Remote upstream Nexus также должен иметь независимый путь, иначе cold miss зависит от Anub'arak. Bypass не должен выключать аутентификацию Nexus, ACL и TLS. При пропуске анализа результат unknown, не «безопасно».

Commit/push не выполнен: условие «всё ок» пока не достигнуто по SLA. Рабочая конфигурация не подменялась. Следующие шаги — реальный test Nexus warm/cold fault matrix, PG/network/feed faults, согласованные SLO/error budget, затем отдельный проверенный commit набора availability changes.

23.11.2026 — по явному указанию пользователя текущая версия с открытыми рисками зафиксирована и отправлена: 34c111f (initial import). Это отменяет предыдущую отметку «push не выполнен», но не означает прохождение SLA-gates. Добавляется отдельный CI gate для availability-first fixture, static и parser/process checks.

23.11.2026 — CI для 30dc7d9 завершился success (run 45150011510): static, четыре parser/process проверки, 21 PG integration check и availability-template Nginx fixture. Текущая версия опубликована; это не production SLA approval.

23.11.2026 — read-only аудит remote upstream реального локального Nexus: REST вернул 403 для Maven/npm/Docker. Топология не подтверждена, P0.4 остаётся открытым. tests/nexus_topology_audit.py сохраняет только обезличенный результат и возвращает exit 2 при неполной проверке; пароль не сохраняется. Корпоративные ресурсы и конфигурация стенда не менялись.

23.11.2026, 15:33 Екатеринбург — устранён дефект аудита топологии: административный REST читается через localhost внутри pod тестового Nexus, а не через artifact-only ingress, возвращавший 403. Read-only проверка трёх репозиториев завершена: Maven, npm и Docker действительно направляют remote upstream в Anub'arak по HTTPS. Обезличенное доказательство: [NEXUS-TOPOLOGY-RESULT.json](NEXUS-TOPOLOGY-RESULT.json). P0.4 теперь подтверждён конфигурацией: обход входной регистрации не устраняет upstream-зависимость холодного cache miss. Отказ не инъецировался, конфигурация не менялась; исправление самой зависимости и warm/cold fault matrix остаются открытыми. Аудитор сохраняет каждый результат в отдельном timestamp-каталоге, не перезаписывая прежние доказательства.

23.11.2026, 16:03 Екатеринбург — добавлен и выполнен реальный TCP reset соединения регистрации: fixture принудительно закрывает transport. Strict auth_request вернул клиенту 500 (1,35 мс); прямой маршрут вернул 200 и исходный SHA (0,73 мс). Повторно прошли 503/timeout/refused, оба входа availability-template, 401/403, query/Authorization, Range/HEAD и однократный POST; дополнительных вызовов Anub'arak из прямого шаблона — 0. [Обезличенный результат](NEXUS-SLA-FAULT-RESULT.json). Это настоящий Nginx с synthetic Nexus/Anub'arak fixture, одиночные запросы; не реальный Nexus, не SLO и не устранение upstream-зависимости. Runner теперь создаёт уникальный каталог каждого прогона, сохраняя прежние доказательства.

23.11.2026, 16:33 Екатеринбург — P0.6 расширен аварийными пробами: upstream принимает POST и обрывает соединение до ответа; Nginx возвращает 502, счётчик подтверждает ровно одну обработку неуспешной загрузки (повтор отсутствует). При обрыве тела с заявленным Content-Length=100 после 7 байт клиент получает IncompleteRead, усечённый артефакт не принимается как полный. Заголовок 200 при уже начатой потоковой передаче не может быть заменён задним числом — клиент обязан проверять полноту/целостность. Все прежние fixture-проверки прошли. Это synthetic Nexus с настоящим Nginx, не проверка реальных Maven/npm/Docker клиентов; P0.6 остаётся частичным. [Текущий результат](NEXUS-SLA-FAULT-RESULT.json).

23.11.2026, 17:03 Екатеринбург — исправлен лимит upload в альтернативном availability-first шаблоне: стандартный Nginx client_max_body_size=1m мог отклонять крупные артефакты с 413 до Nexus. Для обоих входов задан client_max_body_size=0: размер ограничивается существующей политикой Nexus/внешнего ingress, новый шаблон не вводит собственный лимит. Через настоящий шаблон переданы два POST по 2 MiB, оба вернули 201 и точные исходные байты. Все прежние fault/auth/Range/HEAD/no-replay проверки прошли. Квоты и размеры для рабочего размещения должны задаваться явно; шаблон остаётся альтернативой, не применён к Nexus. Тестовый upstream — fixture, не реальный Nexus.

23.11.2026, 17:33 Екатеринбург — в альтернативном Nginx отключена proxy_request_buffering: ранее proxy_buffering off отключал только буферизацию ответа, а тело upload могло целиком накапливаться до передачи Nexus. Для обоих входов проверено потоковое начало POST: клиент отправляет первые 64 KiB из 2 MiB и удерживает остаток; upstream уже видит запрос до завершения отправки. После передачи остатка 201 и байты совпадают. Регрессия auth/fault/Range/HEAD/no-replay прошла. Это Content-Length HTTP/1.1 на fixture; chunked, реальные Docker push и нагрузка диска отдельно не проверены. При медленном клиенте соединение upstream занято дольше; существующие ingress/client timeouts и лимиты параллелизма требуют отдельной настройки. Шаблон не развёрнут на Nexus.

23.11.2026, 18:03 Екатеринбург — закрыт пробел fixture-проверки chunked upload: оба входа альтернативного шаблона принимают PUT с Transfer-Encoding: chunked без Content-Length. Upstream получает запрос после первого фрагмента 64 KiB, пока остаток 2 MiB ещё не отправлен; после завершающего нулевого chunk возвращены 201 и точные байты. Content-Length POST и все прежние fault/auth/Range/HEAD/no-replay пробы прошли повторно. Это проверка HTTP-передачи через настоящий Nginx, не Docker Registry push/token/upload-session и не реальный Nexus. P0.4 по-прежнему открыт.
