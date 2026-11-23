# JVM-прототип: связь ingress UUID со снимком сохранена в PostgreSQL

21 ноября 2026. Добавлен `prototypes/jvm_ingress_link.py` и флаг `link_ingress` у отдельного workflow. В `jvm_ingress_links_proto` сохраняются UUID snapshot и ingress, digest, origin/path, receipt HTTP/registration status, hash evidence и время записи. UUID Nginx в hex-форме нормализуется; ingress UUID уникален, snapshot FK защищает связь, удаление snapshot по retention удаляет его link каскадно.

Запись link входит в ту же транзакцию, что inventory/cache/snapshot, до возврата workflow. Повтор одинаковой связи идемпотентен; другой источник/путь или повтор receipt для другого snapshot отклоняется. API опционально читает link вместе с историческим отчётом в read-only REPEATABLE READ и показывает UUID загрузки и путь в отдельном viewer.

## Проверено

На собственной PostgreSQL: rollback, конкурентная вставка один раз, replay, конфликтующий ingress UUID, отсутствие/неверный digest snapshot, неподтверждённый receipt, обнаружение повреждения и каскадное удаление link. Прочий inventory сохраняется. Дополнительно проверено HTTP-чтение связанного отчёта и полная регрессия прежнего API.

Новый сквозной прогон `jvm-gui-check.py --run NEW-RUN --nexus`: реальный Wicket WAR 9.18.0 прошёл тестовый Nginx/Nexus, SHA, отдельный parser, свежий OSV и свою PostgreSQL. Сохранены 67 PURL, 16 находок, 12 неизвестных JAR; partial. В PostgreSQL prototype создан link ingress UUID `65a915ea-6e50-cf7d-809a-fe05f53a4bfe` → snapshot `6f06012c-1ad9-4c7b-b5b6-27f25a055ce1`. API прочитал его, браузер показал ровно этот UUID; скриншот header просмотрен.

По тому же ingress UUID отдельно проверена PostgreSQL работающей тестовой v32: одна привязка Maven org.apache.wicket:wicket-examples 9.18.0, event done/success и root scan №3604 done. Так один UUID связан с фактической загрузкой, корневым событием и отдельным nested snapshot.

Первый сквозной прогон a завершился GUI timeout без достаточной диагностики. Добавлено сохранение ошибки/DOM и выражения ожидания; полный повтор b прошёл. Причина первого таймаута не доказана, стабильность многократных браузерных запусков этим не заявляется.

Собственные PG/API контейнеры удалены, loopback viewer остановлен, исходная вкладка восстановлена. Корпоративный Nexus, рабочие workloads/PVC и интерфейс v32 не менялись.

## Границы

Это всё ещё отдельный прототип, не штатная очередь/worker основного сервиса. FK связывает таблицы своей БД; межкластерного FK или распределённой транзакции с v32 нет. Сохранение HTTP receipt само по себе не доказывает доставку в другую PostgreSQL — независимая сверка выполнена именно тестом.

Флаг выключен по умолчанию. Если inventory reused и новой загрузки/receipt нет, новая связь не выдумывается: может быть None. Для штатной очереди потребуется передавать доверенный ingress receipt из WAL при постановке задания. Link живёт столько же, сколько snapshot; после retention окно UUID-идемпотентности истекает. Отказы PostgreSQL/перезапуск/большая нагрузка для нового link-пути отдельно не испытывались.

[Сводная корреляция](acceptance.json) · [Новый workflow](workflow.json) · [v32 PostgreSQL](ingress-db.json) · [GUI](result.json) · [Скриншот](header.png) · [Link-тесты](../jvm-links-20261121-b/result.json) · [API-регрессия](../jvm-links-api-compat-20261121/result.json)
