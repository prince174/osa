# JVM-прототип: защищённый read-only API снимков

21 ноября 2026. Добавлен `prototypes/jvm_report_api.py`: GET /api/jvm/reports/{UUID} на отдельном aiohttp application. Проверено реальными HTTP-запросами к TestServer и собственной PostgreSQL: `python benchmarks/nexus-k8s/jvm-store-check.py --run NEW-RUN --api`.

Bearer-токен проверяется до UUID и обращения к данным. Токен не передаётся в URL или JSON ответа. Ответы API имеют Cache-Control: no-store; авторизованные ответы также nosniff. Чтение не запускает загрузку/парсер/фиды, не обновляет timestamps и не создаёт новые scan/event rows.

Успешный ответ явно помечен observation, historical_snapshot=true, freshness_checked=false, dependency_completeness=unknown и usable_as_safety_decision=false. Внутри — сохранённый snapshot со временем записи, источником, digest/версией парсера, fingerprint и оценкой. Это просмотр истории, не текущая проверка безопасности.

## Проверено

- Без токена и с неверным токеном — 401; даже неверный UUID без токена даёт 401 до разбора.
- Авторизованное чтение прежнего реального WAR/OSV-снимка: 67 проверенных PURL, 16 находок, 12 неизвестных JAR, status partial, точное совпадение с сохранённым JSON.
- Некорректный UUID — 400; отсутствующий snapshot — 404.
- Повреждённая evidence возвращает 409 и usable_as_safety_decision=false, без выдачи повреждённого отчёта.
- Отдельный synthetic oversized snapshot проверяет лимит JSON-ответа 2 MiB: 413 report_response_limit. Это лимит выдачи после сериализации, не streaming-memory limit и не пагинация.
- До создания synthetic oversized fixture чтения оставляли ровно один исходный snapshot; новых событий/оценок не создавали.

Прогон a прошёл; b дополнительно проверил большой отчёт. Свои PostgreSQL/client контейнеры удалены; рабочие PVC сохранены. Использованы ранее полученные WAR/OSV-данные, новых загрузок и сетевых запросов фидов не было.

## Границы

API не подключён к рабочему admin_app, Kubernetes или GUI; v32 и корпоративный Nexus не менялись. Нет listing/pagination, сохранения настроек retention или UI. Удалённый по retention UUID пока неотличим от никогда не существовавшего: оба 404; политика tombstone/expired request должна быть определена до CI-интеграции. Тестовый токен из helper относится только к временной БД и не является токеном рабочего сервиса.

[HTTP-проверки и прежний реальный отчёт](result.json) · [Очистка](cleanup.json)
