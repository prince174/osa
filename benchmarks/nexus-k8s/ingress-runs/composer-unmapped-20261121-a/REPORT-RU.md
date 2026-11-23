# Composer без привязки: сквозная приёмка v30

Результат **PASS** на двух изолированных kind-кластерах. Путь: клиент → входной Nginx → тестовый Nexus → Anub'arak WAL → PostgreSQL → GUI. Все четыре deployment Anub'arak обновлены до v30; десять файлов приложения в работающем proxy совпадают с исходниками, [доказательство сборки](../functional/release-v30.json). Режим наблюдения сохранён.

## Неописанный архив

Из публичного Packagist прочитана версия `symfony/process v4.4.1`, GitHub reference `51c0135ef3f44c5803b33dc60e96bf4f77752726`. Привязка этой версии в Anub'arak не добавлялась. GET через Nexus: HTTP 200, 30 788 байт; SHA-256 `bf1bf43fa7b9c0c8d3c92132607caf68529a484934ca6c01a555535b8f88e24d` совпал с публичным Codeload.

UUID `734129a1-2f44-db15-29a0-6ab28f10763a` найден в PostgreSQL: `composer_binding_missing`, пустые subject/version, `resolved=false`; download_components и events отсутствуют. Фиктивный успешный анализ не создавался. Вкладка «Без координат» проверена в браузере: точные URI, UUID и русская причина, ссылок на несуществующий скан нет. [Данные и SHA](package-evidence.json), [GUI-проверка](gui-unmapped/result.json), [снимок](gui-unmapped/unmapped.png).

## Регрессии

- Утверждённый `symfony/process 4.4.0`: две загрузки через Nexus, оба UUID в PostgreSQL, отчёт 3496 завершён с двумя реальными OSV-находками, кэш Packagist свежий. Отчёт, PHP-репозиторий и PURL проверены в [GUI](../gui-composer-unmapped-20261121-a-v30/result.json). Форма сроков хранения сохранена и возвращена к исходным 30 дням.
- Maven/npm: [6 из 6 загрузок](maven-npm-regression.json), SHA, UUID, анализ и API отчётов прошли.
- OCI hello-world: [2 из 2 полных загрузок](../compat-v30-20261121/result.json), неверных digest, потерь, дублей и незавершённых событий нет. Использован действующий результат digest; повторный Trivy не требовался.
- Локальные тесты на временной PostgreSQL ранее подтвердили intake без БД, UUID replay, отказ дискового журнала, авторизацию API и очистку неизвестных записей без удаления ожидающих OCI-тегов: [отчёт](../composer-unmapped-local-v30/REPORT-RU.md).

Это исправление учёта Composer, а не полный Composer registry. Автоматические координаты, backfill старых попыток, другие формы dist URL и новые провайдеры остаются дальнейшей работой. Сам факт регистрации до Nexus не доказывает успешную выдачу; для данного теста HTTP 200 и SHA зафиксированы клиентом отдельно. Корпоративный Nexus не затронут, новый миллионный тест не выполнялся.
