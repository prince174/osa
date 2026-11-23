# NuGet V3 .nupkg — v19

Добавлена регистрация NuGet V3 package-content запросов перед существующим Nexus: kind `nuget`, OSV ecosystem `NuGet`, переключатель `osv_nuget`, endpoint `NUGET_OSV_ENDPOINT`, PostgreSQL-кэш и планировщик `osv-nuget`. В GUI — группа .NET и обычный отчёт/история политики.

Поддержаны стандартный `v3-flatcontainer` и фактический Nexus `v3/content/RESOURCE_INDEX/ID/VERSION/ID.VERSION.nupkg`. Проверяется совпадение имени файла с каталогами; ID приводится к нижнему регистру, версии нормализуются. Сравнение имени в affected/fixed OSV для NuGet также учитывает регистр, поэтому `Newtonsoft.Json` и `newtonsoft.json` не теряют исправленную версию. Поведение остальных экосистем не изменялось.

Изолированный тестовый Nexus: создан `osa-cross-nuget`, V3, remote `https://api.nuget.org/v3/index.json`. Получен его service index, PackageBaseAddress указывает на тот же входной Nginx, а не напрямую на nuget.org. Индекс может содержать внешние endpoints для других функций; гарантия этого теста относится к загрузке package content.

Проверено:

- Два полных GET Newtonsoft.Json 12.0.1 через Nginx/Nexus. SHA-256 совпал с публичным `.nupkg`, внутри ZIP проверены ID/version `.nuspec`, пакетный код не выполнялся.
- UUID обеих попыток найдены в PostgreSQL, resolved/done/success. Отчёт №3420: `pkg:nuget/newtonsoft.json@12.0.1`, одна находка GHSA-5crp-9r3c-p9vr / CVE-2024-21907, исправленная версия 13.0.1, свежий OSV-кэш. Это старая версия для теста, не рекомендация зависимости.
- Штатный Microsoft NuGet CLI 6.14.0 через отдельный localhost port-forward в Nginx: тот же SHA-256 и ровно одно новое успешное компонентное событие в БД. Подпись самого nuget.exe проверена: Authenticode Valid, Microsoft Corporation; SHA инструмента сохранён. Использованы временные config/output/cache, единственный источник Nexus, `DirectDownload`, без зависимостей и изменения пользовательского проекта. Сборка/запуск пакета не выполнялись.
- На отдельной PostgreSQL: нормализация 1/2/3/4 числовых частей и build metadata, регистр, prerelease, несовпадающие имя/версия файла, metadata/symbols/traversal; повторная миграция сохраняет выключенный фид. Проверены durable UUID replay, синтетические vulnerability/MAL, свежий offline-кэш, отказ при просроченном кэше/503 и API отчёта. Синтетические MAL — только в изолированной БД.
- В браузере проверены PURL, находка, исправленная версия 13.0.1, фиды и NuGet-репозиторий. Сроки хранения восстановлены. Maven/npm 6/6, PyPI 3/3, Go 2/2, OCI 2/2 прошли.

Дополнительная проверка `dotnet restore` не выполнялась: загрузка 277,64 MiB закреплённого SDK-образа не завершилась за время проверки и была остановлена после успешной приёмки подписанного NuGet CLI. Образ SDK не запускался; helper подготовлен, но не объявляется прошедшим. [Статус дополнительной проверки](sdk-client-status.json). На хосте SDK отсутствует; системные SDK/пакетные конфиги не устанавливались и не менялись.

Ограничения: NuGet V2, `.snupkg`, полная проверка всех правил NuGet ID/version, анализ IL/достижимости и поиск нового ВПО в содержимом не добавлены. Производственный SCA опирается на координаты, не на сверку `.nuspec`/SHA каждого запроса; содержимое и публичный SHA сверялись в приёмке. Реальный тест получил одну vulnerability и не получил MAL; тестовый MAL подтверждает обработчик, а не полноту источников NuGet ВПО.

Версия `osa-proxy:ingress-digest-v19`, manifest `sha256:8f1bd3614ffd0b463a03a72c35371d8819a253e78e27e82ad8141f03bd2f58c5`. Десять runtime-файлов совпали с исходниками; зависимости не менялись. Режим наблюдения сохранён, корпоративный контур и Compose не обновлялись.

Доказательства: [пакеты/БД/API](package-evidence.json), [подписанный NuGet CLI](standard-nuget-cli.json), [изолированные проверки](../functional/v19-nuget-package-check.json), [runtime](../functional/release-v19.json), [GUI](../gui-nuget-20261120-a-v19/result.json).

Спецификации: [NuGet package content](https://learn.microsoft.com/en-us/nuget/api/package-base-address-resource), [нормализация версий](https://learn.microsoft.com/en-us/nuget/concepts/package-versioning#normalized-version-numbers), [NuGet CLI install](https://learn.microsoft.com/en-us/nuget/reference/cli-reference/cli-ref-install).
