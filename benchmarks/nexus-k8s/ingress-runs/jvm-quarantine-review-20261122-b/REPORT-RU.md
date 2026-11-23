# JVM-прототип: read-only операторский API quarantine

22 ноября 2026. Добавлен опциональный `review_quarantine` у отдельного prototype API и `jvm_quarantine_review.py`. По умолчанию маршруты не подключены. Существующий Bearer middleware проверяет токен до аргументов и чтения PostgreSQL.

GET /api/jvm/quarantine выдаёт только metadata: WAL ID, original_created/recorded_at, причину, число bytes, сохранённый hash и ACK confirmed/unknown. Никакие исходные bytes/JSON или извлечённые поля задания не выдаются. List помечает integrity_checked=false: сохранённый hash в списке ещё не означает проверку целостности.

Страницы 1–100 с keyset cursor recorded_at DESC / wal_id ASC, без OFFSET и глобального COUNT; добавлен соответствующий индекс. GET /api/jvm/quarantine/review?id=... проверяет hash payload/неизменяемых metadata для записи до 256 KiB и возвращает только metadata. Большие записи явно not_checked_size_limit без чтения raw в приложение. ACK watermark — изменяемая доверенная информация БД, не часть криптографической подписи; integrity_scope указан отдельно.

## Проверено

`jvm-store-check.py --run NEW-RUN --quarantine-review` на собственной PostgreSQL + реальном aiohttp TestServer.

- Отсутствие токена даёт 401 до разбора неверного limit; invalid page/cursor дают 400 после авторизации.
- 205 synthetic records с одинаковым recorded_at просмотрены страницами по 17 без дублей/пропусков исходного набора. Вставка новой записи и удаление уже просмотренной cursor-boundary между страницами не сломали продолжение.
- ACK unknown/confirmed видны правильно, raw payload и synthetic sensitive value отсутствуют в ответах.
- Маленькая evidence проверена; большая явно unchecked; повреждённая возвращает 409, отсутствующая — 404.
- POST запрещён (405); no-store действует и на HTTP method errors. Исправлено применение security headers к HTTPException middleware.
- Прежняя API-регрессия snapshot reports прошла полностью: auth, 400/401/404/409/413/no-store/read-only сохранились.

Тесты использовали synthetic quarantine entries, не новые сканы или реальные секреты. Собственные контейнеры удалены, рабочие PVC сохранены. Новых Nexus/OSV-запросов нет.

## Границы

API не включён в рабочий admin_app, GUI v32 или Kubernetes. Операторского browser UI, raw download, redrive и deletion endpoints нет. Listing не является разрешением на удаление; preview/cleaner обязан отдельно проверять актуальные ACK/locks и политику удержания. Нужны явные роли/операторский audit, bounded cleaner/tombstones и job/history retention перед основной интеграцией. Производительность на большой таблице и все конкурентные сценарии не измерялись.

[HTTP-проверки](result.json) · [Snapshot API-регрессия](../jvm-quarantine-review-api-compat/result.json) · [Очистка](cleanup.json)
