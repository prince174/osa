# JVM-прототип: полная остановка своей PostgreSQL и восстановление WAL/jobs

21 ноября 2026. Добавлен `jvm-pg-outage-check.py` и отдельный offline WAL helper. Проверка действительно остановила и запустила **весь собственный PostgreSQL-контейнер**, сохранив его named data volume. Это отличается от предыдущего завершения одного backend.

## Подтверждено

- В своей PostgreSQL заранее сохранены synthetic inventory/feed cache и job. Worker дошёл до hook перед commit, с незакоммиченными snapshot/link.
- PostgreSQL остановлена docker stop; State.Running=false проверен. Worker получил ConnectionRefusedError и вернул deferred. Snapshot/link не были подтверждены.
- Пока PostgreSQL не работала, отдельный процесс **без сети** записал новое задание в SQLite WAL synchronous=FULL на отдельном named volume. Pending=1; процесс завершился, файл остался.
- PostgreSQL запущена из прежнего data volume. Сохранённый job остался processing/attempt=1, незакоммиченные snapshot/link отсутствовали.
- Другой процесс открыл WAL volume и доставил задание в PostgreSQL: before=1, pending=0, jobs=2.
- Новые worker-контейнеры завершили исходный job на attempt=2 после естественного истечения lease и новое буферизованное задание на attempt=1. SQL-время аренды не изменялось вручную.
- Финал: оба jobs done, ровно 2 snapshots / 2 links, без потерь и дублей в данном сценарии.

Окно от начала команды stop до начала команды start около 3 секунд; оно включает время команды остановки и **не является точным измерением недоступности сервера**. Сам факт полной остановки подтверждён отдельно. Результат фиксирует deferred/ConnectionRefusedError, параметры WAL, дренирование и конечные PG-состояния. Логи каждого своего worker сохранены.

Использованы отдельные PostgreSQL и spool named volumes с метками теста. После проверки свои worker/PG контейнеры и оба volume удалены с проверкой меток. Корпоративный Nexus, работающие Kubernetes workloads/PVC и v32 не затронуты.

## Границы

Данные и ingress receipts синтетические; inventory/feed cache прогреты SQL-fixture. HTTP GET/POST во время обработки запрещены тестом, реальных Nexus/OSV-запросов нет. Это короткий собственный stop/start, не отключение питания/потеря диска, длительный outage или массовый поток. Сохранность named volumes не означает восстановление после их уничтожения.

Нет публичного producer endpoint или штатного daemon-релиза: WAL writer/drainer и новые worker запускались тестовым orchestrator. Старт worker при уже недоступной БД, заполнение spool, poison job, job retention и expired UUID semantics ещё требуют работы перед main worker/API/GUI интеграцией. Режим наблюдения сохранён.

Команда: `python benchmarks/nexus-k8s/jvm-pg-outage-check.py` (фиксированный новый каталог evidence; повтор требует нового run-каталога в helper).

[Результаты и PG-состояния](result.json) · [Тестовый envelope](envelope.json) · [Удалённые собственные ресурсы](cleanup.json)
