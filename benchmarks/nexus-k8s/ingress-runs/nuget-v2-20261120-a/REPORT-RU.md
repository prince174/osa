# NuGet V2 через Nexus — v22

Добавлена совместимость компонентных загрузок NuGet V2 с существующим kind `nuget`, нормализацией и OSV-кэшем. На отдельном тестовом Nexus создан `osa-cross-nuget-v2`, remote `https://www.nuget.org/api/v2`, protocol V2. V3-репозиторий не перенастраивался.

Пакетный URL получен из Atom `content/@src`, а не угадан: этот Nexus выдаёт `/repository/osa-cross-nuget-v2/Newtonsoft.Json/12.0.1`. Проверено, что URL ведёт через тот же входной Nginx. Anub'arak теперь разбирает `ID/VERSION`, `package/ID/VERSION` и строго заданную OData-форму `Packages(Id='ID',Version='VERSION')/$value`; metadata без `$value` не создаёт компонентный скан.

Приёмка:

- Два реальных GET бинарного content через Nginx/Nexus. По 3 407 949 байт, SHA-256 `e177f7459ac9a26021de3699ac40095f7a0f98ea30195f320c1f58de1d03c385` совпал с опубликованным V3 `.nupkg` того же пакета. В ZIP проверены ID/version `.nuspec`.
- Подписанный Microsoft NuGet CLI 6.14.0 с отдельным config `protocolVersion=2` скачал тот же пакет через localhost port-forward во входной Nginx. Совпали SHA, Authenticode Valid/Microsoft Corporation; временные output/cache/config изолированы. Пакетный код и сборка не запускались, системные конфиги не менялись.
- В PostgreSQL найдены все три успешные компонентные попытки, UUID уникальны, resolved/done/success; дубли и metadata-попытки — 0. Отчёт №3437: `pkg:nuget/newtonsoft.json@12.0.1`, одна находка OSV, исправленная версия 13.0.1; использован свежий общий NuGet OSV-кэш.
- На отдельной PostgreSQL проверены V2/V3 URI, регистрация трёх V2-форм, отсутствие регистрации Atom metadata, нормализация, миграция с сохранением выключенного фида, replay UUID, синтетический MAL, offline-кэш и отказ при просроченном кэше/503. Реальная сквозная загрузка проверена для root `ID/VERSION`; дополнительные URI-формы — через изолированный HTTP/API тест.
- В браузере проверены отчёт/PURL/фид и обе строки V2/V3 в общей группе NuGet; сроки хранения восстановлены. V3 2/2, Maven/npm 6/6, OCI 2/2 прошли. Trivy повторно не запускался.

Версия `osa-proxy:ingress-digest-v22`, manifest `sha256:1e3cf08e3fab33243157f9ea75834b4c39f0d095e33dac2d0c65d42c94b05094`. Десять runtime-файлов совпали с исходниками; изменён osa.py, обновлена карта маршрутов Nginx. Схема/фиды не расширялись: V2 и V3 используют одну экосистему NuGet. Режим наблюдения сохранён, корпоративный контур и Compose не обновлялись. Временный PostgreSQL удалён.

Область проверки — клиент 6.14 с протоколом V2 и конкретный пакет/версия; старые бинарники NuGet 2.x, symbols, publishing/delete, dotnet restore и причины отказа при блокировках не проверялись. Координатный SCA не анализирует IL/достижимость и новое ВПО в содержимом. Для новых подключений используйте V3: [NuGet.org помечает V2 устаревшим](https://learn.microsoft.com/en-us/nuget/nuget-org/overview-nuget-org).

Доказательства: [Atom metadata](../functional/nuget-v2-nexus-metadata.json), [content/БД/API](package-evidence.json), [CLI](standard-nuget-cli.json), [сверка всех попыток](reconciliation.json), [изолированная проверка](../functional/v22-nuget-package-check.json), [runtime](../functional/release-v22.json), [GUI](../gui-nuget-v2-20261120-a-v22/result.json), [обе строки в GUI](../gui-nuget-v2-20261120-a-v22/nuget-repository.png).
