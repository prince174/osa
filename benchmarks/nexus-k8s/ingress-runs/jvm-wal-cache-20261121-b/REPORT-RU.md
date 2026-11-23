# JVM-прототип: доверенный ingress receipt на cache hit и восстановление WAL

21 ноября 2026. Workflow теперь принимает внутренний `trusted_ingress` envelope (origin, path, receipt), независимо от того, скачивает ли сам анализатор архив или использует digest-cache. Это устраняет отсутствие связи нового CI-request со snapshot при reused inventory. Вход заранее нормализуется/проверяется; после await используются подготовленные неизменяемые значения. Старый UUID с другим или отсутствующим ingress evidence не переписывается.

Добавлен `prototypes/jvm_job_consumer.py`: выключен по умолчанию, читает один внутренний JVM-job из существующего durable_spool.Journal, вызывает workflow и подтверждает outbox только после commit снимка и связи. Идентичность бизнес-запроса находится внутри WAL payload и сохраняется при повторной доставке.

## Проверка

`python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --wal` на собственной PostgreSQL и локальном HTTP-fixture. Единственная синтетическая Maven-координата нужна для контролируемой проверки, не для оценки реальной безопасности WAR. Реальный Nexus/OSV и рабочая очередь в этом цикле не использовались.

1. Прогреты inventory и OSV-кэш: одна загрузка fixture и один запрос локального фида. После этого любые GET/POST запрещены тестовым session — непредусмотренный сетевой вызов немедленно провалил бы проверку.
2. Два новых request UUID и два synthetic ingress receipt записаны в SQLite WAL synchronous=FULL. Журнал закрыт/повторно открыт. Выключенный consumer сохранил оба задания.
3. После SQL-записи snapshot/link, но до commit, **реально завершён только backend worker connection собственной PostgreSQL** через pg_terminate_backend. Транзакция не сохранилась: остался лишь прогревочный snapshot, link rows=0, WAL pending=2.
4. Журнал повторно открыт, worker восстановил SQL-соединение. При следующем commit имитирован сбой до WAL ack. Данные уже в PG, запись остаётся в WAL.
5. Новый reopen/replay того же UUID вернул исторический snapshot, не создал дубль и подтвердил запись. Второе задание использовало inventory-cache и свежий feed-cache, сохранив собственный ingress receipt без HTTP.
6. Попытка заменить receipt исторического UUID отклонена. Итог: 1 inventory, 3 snapshots (прогрев + два задания), 2 links, WAL pending=0, новых сетевых вызовов после прогрева нет.

Прогон a прошёл; после нормализации immutable ingress input полный b повторён. Также прошла регрессия link-store/API: конкурентная запись/replay/rollback, конфликт, целостность, FK cascade и read-only API. Собственные контейнеры удалены, рабочие PVC не затронуты.

## Границы

`trusted_ingress` предназначен только для внутреннего доверенного WAL producer. Он не добавлен в публичный API; аттестация источника/авторизация producer ещё не реализована. Synthetic receipt в тесте не является подтверждением реальной загрузки через Nginx. Если сам анализатор делает повторную загрузку, её receipt остаётся отдельно; связь CI-request использует доверенный исходный envelope.

Это не остановка всего PostgreSQL, не перезагрузка хоста и не доказательство сохранности при потере диска. Журнал переоткрывался в том же test process; окно после commit имитировалось исключением, а не kill процесса. FULL-режим использует уже существующую реализацию spool.

Нет lease/processing/done таблиц, backoff, dead-letter или фонового scheduler для нового consumer; это один gated шаг, не масштабируемая очередь-релиз. Длительный outage, параллельные consumers, expired UUID/tombstones, producer integration и полный process restart ещё требуют проверки. Рабочий v32/worker/UI, OCI и корпоративный Nexus не менялись.

[Основной тест](result.json) · [Link/API регрессия](../jvm-wal-link-compat-20261121/result.json) · [Очистка](cleanup.json)
