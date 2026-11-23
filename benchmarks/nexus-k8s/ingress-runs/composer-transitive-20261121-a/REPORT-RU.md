# Composer: реальная транзитивная зависимость через Nexus

Расширена приёмка Composer: новый временный проект требует **только monolog/monolog 1.27.1**. Из опубликованных метаданных перенесено его `require: psr/log ~1.0`; штатный Composer 2.8.8 сам выбрал доступную в закрытом snapshot версию **psr/log 1.1.4**. Packagist у клиента отключён, прямой require для psr/log в корневом проекте отсутствует. [Проект, lock, архивы и PostgreSQL](standard-composer-client.json).

## Каталог и metadata

Через явный импорт с публичного Packagist добавлены две точные привязки:

| Координаты | GitHub dist path |
|---|---|
| monolog/monolog 1.27.1 | Seldaek/monolog/legacy.zip/904713c5929655dc9b97288b69cfeedad610c9a1 |
| psr/log 1.1.4 | php-fig/log/legacy.zip/d49695b909c3b7628b6289db5479a1c204601f11 |

GitHub owner/repo отличается от имени Composer-пакета: координаты взяты из опубликованных метаданных, не угаданы по пути. [Monolog provenance](monolog-bindings.provenance.json), [PSR provenance](approved-bindings.provenance.json). Две старые привязки Symfony сохранены. Исходный каталог предварительно сверен с действующим, новый каталог прошёл preflight и доставлен всем четырём потребителям через checksum-аннотацию. PostgreSQL содержит четыре привязки, аудит — три изменения каталога за историю. [Сверка каталога и событий](catalog-cohort-proof.json).

Новый immutable packages.json: SHA-256 `468e4a6451e0220556af2aeeed60e5011738d9a907ff4eaf88b14c52c3e78934`, 1223 байта, три пакета / четыре версии. Предыдущие metadata snapshots не перезаписывались. Runtime остаётся **v31-r3**; изменена только конфигурация каталога и добавлен новый metadata-файл тестового Nexus.

## Загрузки и анализ

| Пакет | ZIP, байт | SHA-256 | Отчёт |
|---|---:|---|---:|
| monolog/monolog 1.27.1 | 149408 | 52120ca3fb637ed1a493daa23685d56e545bcdc47d97d0dd6a6615325b69d29d | 3553 |
| psr/log 1.1.4 | 10957 | 965685486b2439218c456e8ad399957891e508ec836f6cf56bbfee0606ae6069 | 3555 |

Для обоих пакетов публичный архив сравнен с загрузками через Nginx/Nexus, имя и require внутри composer.json сверены с metadata. [Monolog](package-evidence.json), [PSR](../composer-transitive-psr-20261121/package-evidence.json). Две контрольные загрузки каждого пакета и по одной загрузке штатным Composer дали **6 различных UUID, все done/success** в PostgreSQL. Оба OSV Packagist-кэша свежие; сохранено 0 находок, без ошибок анализа. Это результат подключённых источников на момент теста, не гарантия отсутствия вредоносного содержимого.

[GUI Monolog](../gui-composer-transitive-20261121-a-monolog/result.json) и [GUI PSR](../gui-composer-transitive-psr-20261121-psr/result.json): завершённые отчёты, отдельные PURL, явный текст о нулевых находках и репозиторий проверены; сроки хранения восстановлены. [Maven/npm](maven-npm-regression.json): 6/6. [OCI](../compat-composer-transitive/result.json): 2/2 полных загрузок, без потерь и дублей.

Helper приёмки обобщён на другие Composer-имена и GitHub-пути; версии выбираются по значению metadata version, включая варианты с префиксом v и без него. Штатный клиент теперь умеет сверять несколько lock-зависимостей, SHA каждого ZIP и отдельное событие PostgreSQL для каждой. Первая проверка helper выявила предположение о ключе `v<version>`; оно исправлено, после чего обе проверки прошли. Изменённые Python-файлы прошли py_compile.

Тест — только разрешение и загрузка одной цепочки зависимостей с минимальными metadata. Scripts/plugins/autoload выключены, требования платформы проигнорированы, код библиотек не исполнялся. Полнота conflict/provide/replace, типы пакетов, PHP install и динамический P2 пока не подтверждены. Временный Composer-контейнер и скачанный клиентский образ удалены, рабочие PVC и прежние данные сохранены. Корпоративный контур не затрагивался, режим наблюдения сохранён.
