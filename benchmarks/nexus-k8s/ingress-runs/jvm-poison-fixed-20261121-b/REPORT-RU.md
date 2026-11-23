# JVM-прототип: повреждённое задание больше не блокирует очередь

21 ноября 2026. До исправления на собственной PostgreSQL воспроизведён дефект: первый job с повреждённым payload дважды вызывал ValueError при claim; транзакция откатывалась, и следующее корректное задание оставалось stored. Это бесконечная блокировка на одном UUID без увеличения attempts.

## Исправление

Claim теперь проверяет checksum, schema/version/types, соответствие payload request UUID ключу строки, digest, буквальные artifact paths и HTTP(S) endpoints без credentials/query. Некорректный job атомарно переводится в dead с безопасным error code и одним переходом истории; payload и исходный hash не переписываются, чтобы оставить evidence для разбора. Выбор продолжается к следующему заданию.

Один claim изолирует максимум 32 poison jobs, затем отдаёт управление scheduler. Следующий вызов продолжает очистку. SQL-ошибки не проглатываются: quarantining относится только к ошибкам проверки payload. Валидация также применяется до нового enqueue, с пределом 64 KiB на job и запретом неизвестных полей, которые иначе могли бы молча игнорироваться. Проверка origin/path вынесена в общий helper parser pipeline, поведение допустимых адресов сохранено.

## Проверено

- Baseline: две повторные ошибки claim блокируют следующий stored job.
- После исправления: неправильные checksum, schema, UUID identity и endpoint изолируются в dead; два конкурентных worker получают следующее корректное задание ровно один раз.
- Содержимое четырёх повреждённых строк и их hash совпадают с данными до quarantining; история содержит один dead-переход на каждую.
- Некорректные producer inputs (unknown field, boolean version, URL с credentials, oversized body, неверные типы source/receipt status) отвергаются до вставки; строк нет.
- Дополнительная пачка 40 poison jobs: первый вызов изолировал 32 и вернул None, следующий — оставшиеся 8 и выбрал корректное задание. Итог: 44 dead / 2 queue done.
- В poison-тесте done выставлялся непосредственно внутри транзакции queue.complete: это проверка очереди, **не два новых скана или snapshot**. HTTP, Nexus, OSV и parser в нём не запускались.
- Отдельно полностью прошла прежняя lease/workflow-регрессия: fencing откатывает stale evidence, текущая completion атомарна с snapshot/link, renewal/backoff/exhaustion и wall-clock guard сохранились.

Команды: `jvm-store-check.py --run NEW-RUN --poison` и `--leases`. Собственные PostgreSQL/client контейнеры удалены; рабочие PVC и v32/worker/UI не менялись.

## Границы

Это изоляция **уже находящихся в PostgreSQL jobs**. Некорректный envelope в SQLite WAL до enqueue ещё может требовать отдельной quarantine/dead-letter политики: автоматически подтверждать и терять его нельзя. Нет GUI dead-letter review/redrive, job/history retention, allowlist всех origins или проверки под нагрузкой. Endpoints должны поступать из доверенной внутренней конфигурации; синтаксическая проверка URL не является SSRF sandbox.

[Baseline блокировки](../jvm-poison-baseline-20261121/result.json) · [Исправление](result.json) · [Lease/workflow-регрессия](../jvm-poison-lease-compat-20261121/result.json) · [Очистка](cleanup.json)
