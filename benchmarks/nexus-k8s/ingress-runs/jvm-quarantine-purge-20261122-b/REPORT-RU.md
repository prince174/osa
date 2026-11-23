# JVM-прототип: ограниченная очистка quarantine payload с tombstones

22 ноября 2026. Добавлен `prototypes/jvm_quarantine_retention.py`. Cleaner **выключен по умолчанию**, не связан с рабочим scheduler или GUI. Удаление включалось явно только в собственной временной PostgreSQL теста.

## Правила

Удаляются только payload с подтверждённым WAL ACK старше срока (по умолчанию 30 дней). NULL/свежий ACK не подходят. Порция 1–1000, суммарный бюджет проверки bytes по умолчанию 16 MiB (максимум 64 MiB). Перед удалением проверяются hashes payload/неизменяемых metadata; повреждённые и превышающие бюджет записи сохраняются.

Cleaner использует transaction-wide singleton lock, FOR UPDATE SKIP LOCKED, неблокирующий per-ID advisory lock и повторную проверку ACK под lock. Save/record_ack используют тот же per-ID lock. В одной транзакции сначала создаётся **metadata-only tombstone**, затем удаляется raw payload. Ошибка откатывает оба действия.

Tombstone сохраняет WAL ID, исходную created-строку, payload/evidence hash, причину и ACK/purge timestamps, но не исходные bytes. Старый spool replay с тем же evidence не восстанавливает удалённый payload; другой payload под тем же ID отклоняется. Review API для известного истёкшего ID теперь возвращает 410, а не 404. Это политика именно quarantine WAL ID, не всех job/snapshot UUID.

## Проверено

`jvm-store-check.py --run NEW-RUN --quarantine-purge` на собственной PostgreSQL, synthetic forensic bytes.

- Default disabled, busy cleaner и некорректные параметры; неизвестные/свежие ACK, active locks, corrupt bytes и недостаточный byte budget не приводят к удалению.
- Исключение между tombstone INSERT и payload DELETE откатывает оба изменения.
- Concurrent save старого WAL ждёт завершения cleaner и затем видит tombstone, не создавая raw строку заново.
- Конфликтующий evidence для expired ID отклоняется. HTTP review известного expired ID даёт 410/no-store.
- Реальный вызов intake на восстановленном synthetic FULL-WAL с expired ID подтверждает запись по tombstone, не создаёт raw payload и оставляет pending=0.
- Backlog очищается порциями 2/1. Всего удалено 4 synthetic payload, сохранены 4 tombstones; ещё 4 payload (unknown/fresh/large/corrupt) остались.
- Прежние ACK-window и metadata-review API регрессии прошли.

Собственные контейнеры удалены; новых сканов, реальных ingress receipts, Nexus/OSV-запросов и изменений v32/PVC не было.

## Границы

Tombstones пока без TTL: их метаданные удерживают идемпотентность, это не полное стирание всех сведений. До релиза нужны согласованная metadata retention-политика, аудит оператора и миграция схемы. Операторские delete/redrive endpoints и GUI controls не добавлены.

Corrupt/oversized записи могут требовать отдельной проверки/большего бюджета; повторяющиеся skipped строки могут занимать начало ограниченной порции. Нагрузка и массовое удаление не измерялись. Сценарии старого WAL/возраста управляемые, не восстановление реального backup или потеря питания. Job/history и snapshot UUID expiry остаются отдельной задачей. Удаление PostgreSQL-строк не означает немедленное уменьшение диска.

[Проверки](result.json) · [ACK-регрессия](../jvm-purge-ack-compat-20261122/result.json) · [Review API-регрессия](../jvm-purge-review-compat-20261122/result.json) · [Очистка](cleanup.json)
