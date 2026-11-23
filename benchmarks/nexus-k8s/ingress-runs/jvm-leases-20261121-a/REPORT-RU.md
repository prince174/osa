# JVM-прототип: PostgreSQL очередь, lease и атомарное fencing

21 ноября 2026. Добавлены `prototypes/jvm_job_queue.py` и `jvm_lease_consumer.py`. Проверка: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --leases` на собственной PostgreSQL и локальном synthetic HTTP-fixture. Рабочая очередь v32, worker/UI, Kubernetes и корпоративный Nexus не менялись.

## Модель

Текущее состояние задания в jvm_jobs_proto: stored → processing → done; после ошибки stored с available_at/backoff или dead при исчерпании попыток. История переходов — отдельная append-only jvm_job_states_proto. Проверяется текущее состояние, а не отсутствие processing в истории: это позволяет восстановление и retry.

Claim использует FOR UPDATE SKIP LOCKED, случайный token, worker, attempts и lease_until. Истёкшая аренда может быть получена новым worker с новым token; истёкшая последняя попытка переводится в dead ограниченным reaper. Есть отдельные renew и fail API. Параметры lease/retry ограничены, payload имеет fingerprint и не меняется при повторном enqueue UUID.

Завершение задания выполняется в той же транзакции, что inventory/cache/snapshot/ingress link. Token и lease проверяются через **clock_timestamp()**, не стабильное на начало транзакции now(). Старый worker не может сохранить даже свои промежуточные доказательства: stale completion откатывает весь workflow. Completion вне транзакции запрещён. Исторический replay также проходит completion fence.

Новый WAL bridge подтверждает исходную FULL-WAL запись после commit **stored job в PostgreSQL**, а не после анализа: далее сохранность задания обеспечивает PG queue. Потерянный enqueue ACK вызывает идемпотентный повтор по UUID. Прежний one-job helper остаётся отдельным экспериментом, не заменён незаметно.

## Проверено

- Потеря ACK после enqueue и reopen WAL дают одну stored-запись и один stored-переход, pending=0.
- Два конкурентных claim получают одно задание ровно один раз.
- После искусственного истечения lease новый token получает attempt=2; выполнение старого worker отклоняется и откатывает snapshot/link целиком.
- Текущий token сохраняет snapshot/link и done атомарно. Основная история: stored, processing, processing, done.
- Старый token не может renew/fail уже завершённое задание.
- Renew рабочей аренды успешен; retry delay блокирует ранний claim. Вторая неуспешная попытка при max_attempts=2 переводит в dead.
- Две истёкшие попытки без завершения также дают dead. В отдельной транзакции с pg_sleep доказано: fence отвергает lease, истёкшую после начала транзакции.
- После прогрева все запросы HTTP запрещены тестовым session. Повторный workflow использует inventory/feed cache и сохраняет trusted ingress link без сети.
- Итог: 3 jobs (1 done / 2 dead), 2 snapshots (прогрев + основной job), 1 link. Предыдущая WAL/SQL-backend-loss регрессия полностью прошла после добавления completion hook.

Собственные контейнеры удалены; данные синтетические, реальный Nexus/OSV не вызывались. Лимиты клиента/PG из helper сохранены; worker names не означают реальные отдельные процессы.

## Границы

Истечение/перезапуск аренды здесь моделировались SQL-изменением времени и новым claim в том же test process. **Реальный kill/restart worker-контейнера и остановка всего PostgreSQL этим циклом не проверялись.** Предыдущий WAL-тест отдельно проверяет потерю одного SQL backend.

Нет daemon loop с автоматическими renew/fail/backoff, producer wiring к основному Nginx, job/history retention, GUI управления очередью, обработки corrupt/poison job или масштабной нагрузки. Длинные транзакции/advisory locks требуют оценки. Просроченные UUID/tombstones пока не определены. До этих проверок это gated prototype, не готовый штатный worker-релиз.

[Проверки](result.json) · [WAL/SQL-loss регрессия](../jvm-leases-wal-compat-20261121/result.json) · [Очистка](cleanup.json)
