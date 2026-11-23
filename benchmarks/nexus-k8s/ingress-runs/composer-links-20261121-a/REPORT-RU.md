# Composer: сохранение dependency links и реальный virtual provider

Импортёр и генератор статического индекса теперь сохраняют `require`, `conflict`, `provide`, `replace`. Ранее три последних поля терялись при подготовке снимка/индекса. Их назначение описано в [официальной схеме Composer](https://getcomposer.org/doc/04-schema.md#package-links). Добавлена общая проверка: JSON-объект не более 2000 связей на поле, имена до 201 символа, непустые строковые ограничения до 1024 символов без управляющих знаков. Грамматику ограничений по-прежнему разбирает Composer; это не полная реализация его schema/solver.

## Настоящий Composer, синтетические offline fixtures

[Результат](result.json): контейнер с закреплённым Composer 2.8.8 запущен с `--network none`; только внутренний PHP HTTP-сервер обслуживает четыре статических индекса из read-only fixtures. Выполнен `update --no-install`, архивы не скачиваются, scripts/plugins отключены. Синтетические пакеты не публиковались в Nexus и не писались в PostgreSQL.

| Сценарий | Ожидаемый и полученный результат |
|---|---|
| provide удовлетворяет virtual require | exit 0, два ожидаемых пакета в lock |
| replace с self.version удовлетворяет отсутствующий original | exit 0, root и replacer в lock |
| conflict запрещает принудительно выбранную несовместимую версию | exit 2 |
| тот же набор без conflict — контроль | exit 0 |

Проверены также **28** некорректных dependency maps: массив/null вместо объекта, неверные типы, имя с управляющим знаком, пустая/слишком длинная строка и превышение количества. Сохранение связей в provenance и в packages.json проверено отдельно. [Регрессия индекса](index-regression.json), [паритет deploy-preflight с парсером сервиса](deploy-regression.json) прошли.

## Реальные пакеты через тестовый Nexus

Повторно импортирована существующая версия Monolog из публичного Packagist: [provenance](approved-bindings.provenance.json) сохраняет настоящий `provide: psr/log-implementation = 1.0.0`, а также `require: psr/log ~1.0`. Каталог привязок остался прежним — четыре версии. Опубликован новый immutable [packages.json](packages.json), содержащий реальные связи.

Корневой тестовый проект требует **monolog/monolog 1.27.1 и virtual psr/log-implementation 1.0.0**. Штатный Composer, с отключённым Packagist, удовлетворил virtual require через Monolog и разрешил транзитивный psr/log 1.1.4. В lock и архивном кэше ровно два физических пакета; virtual package отдельным архивом не выдавался. [Проект, lock, SHA и события БД](standard-composer-client.json).

- ZIP Monolog SHA-256 `52120ca3fb637ed1a493daa23685d56e545bcdc47d97d0dd6a6615325b69d29d`.
- ZIP psr/log SHA-256 `965685486b2439218c456e8ad399957891e508ec836f6cf56bbfee0606ae6069`.
- Две контрольные загрузки Monolog и две загрузки штатным Composer дали **4 отдельных done/success UUID** в PostgreSQL; сканов `psr/log-implementation` — **0**. [Сверка](database-proof.json).
- OSV-анализ завершён, сохранено 0 находок; это результат подключённых источников, не доказательство отсутствия любого ВПО.
- [GUI Monolog](../gui-composer-links-20261121-a-virtual/result.json) и [GUI PSR](../gui-composer-transitive-psr-20261121-virtual/result.json): отчёты 3553/3555, PURL, нулевые находки и репозиторий проверены. Сроки хранения восстановлены после проверки формы.
- [Maven/npm](maven-npm-regression.json): 6/6; [OCI](../compat-composer-links/result.json): 2/2, потерь и дублей нет. Изменённые Python-файлы прошли py_compile.

Runtime остаётся v31-r3, каталог и политики Anub'arak не менялись. На стенде добавлен только новый metadata snapshot. Синтетические conflict/replace доказаны **только локальным solver-тестом**, не реальными архивами через Nexus. Реальный provide прошёл полный путь загрузки и анализа. Временные контейнеры и скачанные клиентские образы удалены, прежние snapshots и рабочие PVC сохранены; корпоративный контур не затронут.

Полная установка, autoload/type/plugin поведение, require-dev, динамический P2 и автоматический latest не добавлялись. В реальном тесте scripts/plugins/autoload отключены, требования платформы проигнорированы, код библиотек не запускался. Режим наблюдения сохранён.
