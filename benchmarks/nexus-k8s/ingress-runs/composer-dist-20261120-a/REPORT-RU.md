# Composer approved dist — пилот v29

21.11.2026 по Екатеринбургу, 20.11.2026 UTC. **PASS только для зафиксированного каталога GitHub dist.** Это ограниченный самостоятельный Composer-маршрут, не общий Packagist registry. Путь без привязки пропускается без регистрации/SCA; выдача Nexus продолжается. Режим наблюдения сохранён, корпоративный контур не менялся.

## Идентичность пакета

Из опубликованных [метаданных Packagist](https://packagist.org/packages/symfony/process.json) выбран `symfony/process v4.4.0`: dist.reference `75ad33d9b6f25325ebc396d68ad86fd74bcfbb06`, исходный GitHub API zipball. Для Nexus raw proxy URL преобразован в соответствующий Codeload `symfony/process/legacy.zip/<commit>`. До скачиваний в Anub'arak загружена точная привязка пути к `symfony/process 4.4.0`; запрос не может подменить версию query-параметром. Snapshot сохранён в settings PostgreSQL и audit_log.

Версия взята из метаданных, а не из ZIP/commit имени. Слово approved относится к доверенной привязке координат, **не к разрешающей политике**. Старая уязвимая версия выбрана только для проверки находок, PHP-код библиотеки не запускался. [Snapshot](metadata-snapshot.json), [привязка](approved-bindings.json).

## Сквозная приёмка

Клиент → входной Nginx → тестовый Nexus raw proxy → Anub'arak WAL → PostgreSQL → OSV Packagist → GUI.

- Два HTTP GET одного публичного ZIP, каждый **30 788 байт**; checksum публичного Codeload и Nexus совпал: **`797e3454383e4ab2b14dd8fee36bf248735505f77722bca3c2d516ed962b8528`**. В ZIP проверены composer.json/name и require без исполнения/извлечения на host.
- Стандартный **Composer 2.8.8 / PHP 8.4.7** в закреплённом официальном образе выполнил update/install из package-repository с исходным require и переписанным dist.url через тот же Nexus. Packagist выключен для этого проекта, cache/project только в удалённом тестовом контейнере. `--no-audit --no-scripts --no-plugins --no-autoloader --ignore-platform-reqs`: только тест скачивания, не совместимость приложения с PHP 8.4. SHA-256 ZIP в Composer cache совпал с публичным и Nexus.
- **3/3** уникальных клиентских UUID в PostgreSQL: resolved, done, success; 0 потерь/дублей/незавершённых событий. Привязка подтверждена в работающем API-pod и PostgreSQL, **1 запись аудита snapshot**.
- OSV Packagist: **2 finding-записи**, сохранён свежий cache; inventory — `pkg:composer/symfony/process@4.4.0`. Это число записей advisory, не утверждение о двух независимых уязвимостях.
- GUI отчёта **№3496**: координаты, PURL, источники, политика/история и 2 находки. В репозиториях видна группа **PHP / Composer approved GitHub dist**, 3 загрузки. Настройки хранения сохранены/восстановлены; после config-reload GUI повторно прошёл.

[HTTP/checksum](package-evidence.json), [стандартный клиент/lock/cache](standard-composer-client.json), [вывод клиента](composer-client.log), [сверка PostgreSQL/источников](reconciliation.json), [GUI после reload](../gui-composer-dist-20261120-a-v29-reload/result.json), [группа PHP](../gui-composer-dist-20261120-a-v29-reload/composer-repository.png).

## Устойчивость и конфигурация

`composer-package-check.py` на одноразовой PostgreSQL/HTTP-фиде прошёл: whitelist точного пути, неизвестный commit не превращается в координаты, неоднозначные/неверные записи и traversal отвергаются, иной source получает 400, HEAD/метаданные не создают сканы, повтор UUID дедуплицируется, миграция сохраняет отключённый feed. Синтетические vulnerability/MAL проверены только в этой БД. Свежий offline-cache действует, expired+503 не считается чистым результатом; API отчёта прошёл. БД удалена, тестовые MAL в стенд не добавлялись. [Unit](unit-evidence.json).

Изменение списка привязок получает checksum в pod template: повторный deploy **с тем же образом** перезапустил pod и сохранил доступную привязку. [Reload](binding-reload.json). Сначала публикуется новый каталог Anub'arak и завершается rollout, затем клиентские метаданные с новыми dist URL. Планировщик `osv-composer` зарегистрирован, первое состояние idle: просроченных записей нет; принудительное фоновое обновление live-кэша не проводилось.

Maven/npm: **6/6** через Nginx/Nexus/PG/API. OCI: **2/2** полные загрузки, оба digest reuse, 0 потерь/дублей, без нового Trivy. [Пакетная регрессия](maven-npm-regression.json), [OCI](../compat-v29-20261120/result.json). Все 10 runtime-файлов совпали с исходниками: [v29 provenance](../functional/release-v29.json). Контейнер/временный проект/кэш Composer и скачанный клиентский образ удалены; стендовые PVC/результаты сохранены.

## Что не покрыто

Автоматический Packagist/P2 proxy, новые/неизвестные dist URL, несколько версий с одинаковым URL одного commit, dev/VCS/source install, другие провайдеры и приватная авторизация не реализованы. Каталог задаётся конфигурацией развёртывания, GUI управляет фидами и политиками, но не импортом каталога. Поддержан конкретный публичный GitHub legacy.zip/40-hex commit и записанная версия, без угадывания.

SCA выполняется по зафиксированным координатам и известным сигналам OSV/OpenSSF. Проверка SHA — свидетельство этого теста; постоянной побайтовой верификации ZIP сервисом и поиска нового ВПО нет. Динамическое распределение metadata/каталога и обработка пропущенных путей остаются в TODO. Стандартный [Composer package repository](https://getcomposer.org/doc/05-repositories.md#package) позволяет повторить ограниченный режим, но не заменяет metadata gateway для общего потока.
