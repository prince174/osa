# JVM-прототип: durable quarantine некорректных WAL-envelopes

21 ноября 2026. Добавлен `prototypes/jvm_wal_quarantine.py` и отдельный флаг `quarantine_invalid` в экспериментальном WAL→PG intake. По умолчанию флаг выключен. Это продолжение PG poison-job isolation: теперь можно сохранить некорректный producer envelope до попытки enqueue, не теряя его и не блокируя следующий корректный job.

Intake читает исходный SQLite payload под lock до JSON-декодирования. Некорректные schema/identity или JSON/UTF8 записываются в свою PostgreSQL quarantine-таблицу: WAL ID, исходная created-строка, **точные bytes**, причина, SHA payload и evidence metadata, recorded_at. BYTEA сохраняет даже невалидный UTF8/JSON. Payload не публикуется в логах или публичном API.

Ack исходной WAL-записи выполняется только после commit quarantine либо нормального PG job. При недоступной PG ошибка не превращается в quarantine и не подтверждает WAL. Повтор после потерянного ACK идемпотентен по WAL ID и сохраняет исходное recorded_at. Конфликтующий ID или повреждение уже сохранённой evidence вызывает ошибку без перезаписи и без ACK.

## Проверено

Команда: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --wal-quarantine` на собственной PostgreSQL и временном FULL WAL.

- Default gate не подтверждает невалидный job; все 4 записи остаются в WAL.
- Контролируемая ConnectionRefusedError pool до записи также оставляет 4 WAL / 0 quarantine. В этом цикле это инъекция ошибки pool, не повторная остановка всего сервера.
- После commit первого quarantine имитирован сбой до ACK: PG содержит evidence, WAL остаётся прежним. Close/reopen и повтор не создают дубль.
- Неверная schema, незаконченный JSON и невалидные UTF8 bytes сохранены в 3 quarantine rows; исходные bytes совпали. Следующее корректное задание сохранено в PG stored. Нормальный поток: WAL pending=0, PG quarantine=3, jobs=1.
- Отдельный отрицательный контроль повторно использовал старый WAL ID с другими bytes. Он **остался pending=1**, исходная PG evidence не изменилась. Это намеренный отказ от потери/подмены данных; конфликт требует оператора.
- Повреждение quarantine payload обнаруживается checksum-проверкой.
- Lease/workflow-регрессия прошла: прежний enqueue replay, claim/fencing/atomic completion/retry сохранились после изменения raw intake.

Журнал переоткрывался в том же test process, lost ACK имитирован исключением. Это не новый process/host restart. Данные синтетические, новых сканов, Nexus/OSV-запросов или реальных ingress receipts не было. Собственные контейнеры удалены; рабочий v32, PVC и основной producer не менялись.

## Границы

Нет операторского API/GUI, redrive, TTL или безопасной политики удаления quarantine. Конфликтующий ID специально не пропускается автоматически. Не испытывались повреждение страниц самого SQLite, потеря диска, большие forensic payload и поток под нагрузкой. Доступ к raw Journal.conn пока адаптер прототипа, не новый публичный spool API.

До основной интеграции нужны управление сроками/защитой не подтверждённой evidence, job/history retention и expired UUID semantics. Прежняя проверка полной остановки PG остаётся отдельной: здесь verified именно invalid-envelope intake и ACK-порядок.

[Проверки](result.json) · [Lease/workflow-регрессия](../jvm-wal-quarantine-lease-compat/result.json) · [Очистка](cleanup.json)
