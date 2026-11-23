# Readiness проекции: атомарная публикация и параллельная установка

Добавлен экспериментальный [installer/readiness helper](../../projection_readiness_proto.py). Он пока **не импортируется работающим Anub'arak, schema.sql или Dockerfile**. Проверка выполнена только в отдельной PostgreSQL с 2000 синтетических events, без Nginx/Nexus/скачиваний/сканеров. [Тест](../../projection-readiness-check.py), [результат](result.json), [среда и cleanup](environment.json).

## Контракт

- Transaction-scoped advisory lock сериализует installers. Свежая установка выполняет bootstrap/backfill и создаёт триггеры в одной транзакции.
- Только после проверки объектов публикуется settings marker `repository_projection_proto_ready`: version, ready, SHA-256 исполняемого SQL и fingerprint колонок/триггеров/функций. До commit внешний reader получает ready=false.
- Проверяются шесть ожидаемых NOT NULL колонок, подходящий non-deferrable PK с валидным ready index, четыре включённых statement triggers, transition-table aliases, функции и их определения.
- Повтор той же готовой версии проверяет metadata и **не выполняет TRUNCATE/backfill повторно**. Неизвестный SQL hash, повреждённые объекты или существующая таблица без marker отвергаются; автоматического rebuild нет.
- Readiness reader проверяет marker и metadata в repeatable-read read-only транзакции. Это startup gate, не постоянная сверка всех data rows и не защита от произвольного административного SQL.

## Проверенный результат

1. Ошибка после backfill, но до marker publication, откатывает таблицу, функции и triggers; исходные 2000 events сохранены, marker отсутствует, ready=false.
2. Два параллельных installers: первый удержан внутри транзакции, второй ожидает advisory lock. Внешний observer не видит готовность. После release результаты **changed=true / changed=false**, ready=true, одна завершённая установка.
3. Активный repeatable-read reader уже читает проекцию. Повтор installer завершился за **0,0028 с** без rebuild/блокировки этого reader; его 2000 строк остались доступны.
4. Изменённый SQL artifact, отключённый trigger, подменённое тело trigger function и deferrable PK приводят к ready=false и отказу installer без автоматической починки/rebuild.
5. Удаление marker при существующей таблице также приводит к отказу, а не к разрушительному пересозданию. После восстановления исходных объектов/marker readiness снова true; counts источника и проекции равны 2000.

Маркер зафиксирован с SQL SHA-256 `a9746c61aa622acec8654c91461a8c012cdce71d75edf1d8db8af63781813f64`. Fingerprint и все флаги результата сохранены в JSON. Первое выполнение выявило необходимость явно приводить внутренний PostgreSQL char у tgenabled к text в драйверном контракте; исправлено, итоговый полный тест прошёл.

## Граница внедрения

Это только локальный gate. Реальный startup приложения, rolling upgrade/downgrade между образами, live-size backfill и переключение API на projected SQL ещё не выполнялись. Проверка marker не доказывает отсутствие ручного изменения data rows; для этого нужны контроль корректности и корректно управляемые права/миграции. Меняющийся SQL требует отдельной версии/миграции, автоматическое переопубликование hash не предлагается.

Из предыдущих этапов сохраняются [точность на миллионе синтетических событий](../repository-projection-20261121-a/REPORT-RU.md), [WAL при writer lock](../projection-migration-wal-20261121-a/REPORT-RU.md) и измеренная [цена записи](../projection-writecost-20261121-a/REPORT-RU.md). Значимый рост INSERT/WAL не объявляется приемлемым до настоящего нагрузочного теста через Nexus.

Временный PostgreSQL-контейнер с auto-remove удалён. Runtime v32, deployments, прикладные данные Kubernetes, политики, фиды, каталог и рабочие PVC этим тестом не изменялись; корпоративный контур не затронут, режим наблюдения сохранён.
