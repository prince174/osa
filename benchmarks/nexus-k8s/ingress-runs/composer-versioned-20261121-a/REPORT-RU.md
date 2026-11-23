# Composer: неизменяемая публикация metadata snapshot

К тестовому helper добавлен режим `--publish-index FILE --versioned-index`. Он сериализует JSON с сортировкой ключей, без пробелов, в UTF-8, вычисляет SHA-256 и размещает индекс под `<digest>/packages.json` в отдельном тестовом raw-hosted репозитории `osa-composer-index-pilot`. Перед записью проверяется наличие объекта: совпадающее содержимое переиспользуется, отличающееся не перезаписывается. После GET проверяются JSON и SHA-256 полученных байтов. Секрет Nexus передаётся в процесс через stdin, в отчёты не попадает.

Опубликован snapshot `d98098cbe31e70c09f9b6ac543ec3eb31df45a6c78bc16ae682db39ab75fc058`, **672 байта**, две версии symfony/process. [Первая публикация](package-evidence.json) дала `created=true`; [повторная](../composer-versioned-replay-20261121/package-evidence.json) — `created=false`, тот же URL и SHA. Старый корневой `packages.json` остался доступен с прежними 707 байтами и SHA. [Сверка публикации и прежнего корня](publication-proof.json).

## Сквозная приёмка

- Закреплённый Composer 2.8.8 прочитал metadata по URL с digest в пути. В [его проекте и результате](standard-composer-client.json) сохранён реальный `type: composer` и snapshot URL. [Access log Nginx](metadata-access.json) подтверждает два metadata GET HTTP 200 от двух запусков клиента.
- Dist URL по-прежнему ведёт через Nginx → Nexus → Anub'arak. ZIP symfony/process 4.4.1: SHA-256 `bf1bf43fa7b9c0c8d3c92132607caf68529a484934ca6c01a555535b8f88e24d`; версия и commit в lock совпали. PostgreSQL/OSV: отчёт **3521**, две находки.
- [Полная сверка текущего теста](cohort-proof.json): 6 различных завершённых событий — четыре контрольных загрузки двух helper-прогонов и две загрузки стандартным Composer. Потерянных и повторяющихся UUID в этом наборе нет.
- Первый проверяющий SQL смешал одновременно выполнявшиеся Composer и helper-загрузки. Ограничение тестового запроса уточнено по координатам и отсутствию helper-маркера `osa_run`; проверка повторно прошла. Все шесть реально выполненных загрузок, включая первую, отдельно найдены завершёнными в БД.
- [GUI](../gui-composer-versioned-20261121-a-snapshot/result.json): отчёт, PURL и репозиторий проверены, форма сроков возвращена к исходным значениям.
- [Maven/npm](maven-npm-regression.json): 6/6; [OCI](../compat-composer-versioned-20261121/result.json): 2/2 полных загрузок, без потерь и дублей. Синтаксис изменённых Python-helper проверен.

Runtime и каталог Anub'arak не менялись: `ingress-digest-v31-r3`, две привязки. В Kubernetes создан только новый metadata-объект тестового Nexus; старый индекс не заменён. Временные Composer-контейнеры и скачанный клиентский образ удалены, рабочие PVC сохранены. Корпоративный контур не затронут.

Это pinning metadata для download-only пилота. Переключение mutable latest, автоматическая раскатка новых URL в CI, metadata TTL/сборка мусора, полная семантика PHP install и динамический P2 gateway пока не реализованы. Хеш metadata не заменяет проверку байтов ZIP: SHA архива сверялся отдельно при приёмке. Scripts/plugins/autoload выключены, platform requirements проигнорированы, код библиотеки не исполнялся. Режим наблюдения сохранён.
