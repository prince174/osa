# JVM-прототип: учёт WAL ACK перед будущей ротацией quarantine

22 ноября 2026 (Asia/Yekaterinburg). Добавлен nullable `wal_acked_at` и внутренний record_ack в экспериментальной PG quarantine. Intake опционально записывает этот watermark **после успешного SQLite ACK**, с проверкой payload fingerprint. По умолчанию запись watermark выключена. Неизменяемая evidence и recorded_at не переписываются.

Это подготовка безопасной ротации, не включённая очистка. Новый retention_candidates — только read-only preview: записи с неизвестным ACK исключены, возраст считается от подтверждённого wal_acked_at, не от давнего recorded_at. Повторно обнаруженная в WAL запись заново снимает старый watermark до commit intake и закрепляется до нового ACK: восстановленная копия spool не должна попадать под прежний срок.

## Проверено

Команда: `jvm-store-check.py --run NEW-RUN --quarantine-ack` на собственной PostgreSQL и temporary FULL WAL, с синтетическими invalid envelopes.

- Сбой callback после SQLite ACK, но до PG watermark: WAL уже пуст, evidence в PG есть, ACK остаётся NULL и не попадает в кандидаты независимо от возраста recorded_at.
- Нормальный ACK записывает watermark. Принудительно старый recorded_at со свежим ACK ещё не делает запись кандидатом.
- Искусственно состаренный ACK даёт ровно одного кандидата; никаких строк не удаляется.
- Контролируемая ConnectionRefusedError pool после локального ACK не теряет evidence: ack_recorded=false, NULL watermark остаётся защищённым.
- После независимой проверки отсутствия ID в данном test WAL повторный record_ack успешен; следующий вызов идемпотентен и не меняет timestamp.
- Неверный fingerprint отклоняется; неизвестный ACK не подтверждается по одному лишь возрасту.
- Повторный intake ранее подтверждённой старой записи закрепляет её заново: кандидатов стало 0 вместо 1.
- Полная прежняя quarantine-регрессия прошла: raw JSON/UTF8, lost ACK replay, конфликт ID и сохранение WAL при ошибке БД не изменились.

Итог: 3 quarantine rows, **0 удалённых строк**. Возраст моделировался SQL, сбои — callback/pool injection, не реальным отключением PG/процесса. Собственные контейнеры удалены; рабочий v32, producer, API/GUI и корпоративный контур не менялись.

## Границы

Если процесс завершился между локальным ACK и watermark, запись консервативно закрепляется до проверки оператором. Автоматически доказывать отсутствие ID во всех replica/spool источниках пока нельзя; ручная функция предназначена только для доверенного внутреннего caller после проверки конкретного WAL.

Preview не является разрешением удалить перечисленные UUID позже: будущий cleaner обязан повторно проверить условия под блокировкой в той же транзакции. Здесь cleaner/TTL deletion, tombstones, review/redrive API и основной GUI не реализованы. Для существующей долговечной prototype DB нужна явная миграция новой колонки; SCHEMA-тесты выполнены на свежей своей БД, не на production migration.

[Основные проверки](result.json) · [Предыдущая quarantine-регрессия](../jvm-quarantine-ack-compat-20261122/result.json) · [Очистка](cleanup.json)
