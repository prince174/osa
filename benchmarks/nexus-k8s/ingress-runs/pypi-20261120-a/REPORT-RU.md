# PyPI wheel / sdist: сквозная приёмка v13

Развёрнут `osa-proxy:ingress-digest-v13`, manifest list `sha256:f0510d347254cc997ff99661d89dc43b3ac37d0411cd2e4e911a10dfcd427273`.

## Путь интеграции

`pip / HTTP → входной Nginx → Nexus PyPI proxy → public PyPI`. Перед выдачей артефакта Nginx регистрирует попытку в Anub'arak через auth_request: постоянный WAL → PostgreSQL → пакетный воркер → OSV/OpenSSF → политика → GUI.

Simple API, метаданные и переписывание download URL обслуживает Nexus. Anub'arak принимает регистрации файлов wheel, .tar.gz и .zip sdist, определяет нормализованные имя/версию через packaging 26.3 и выполняет SCA по координатам. Прямой Anub'arak content-route /pypi/ не добавлен. В этом тесте используется только новый локальный osa-cross-pypi; корпоративный Nexus не менялся.

## Реальная приёмка

- До запуска requests 2.31.0 отсутствовал в assets тестового PyPI-репозитория.
- Штатный `python -m pip download` прошёл через Simple API Nexus, без зависимостей и локального pip-кэша, только wheel. Файл не устанавливался.
- Затем wheel и sdist .tar.gz скачаны HTTP-клиентом через тот же Nginx/Nexus. URL проверены на принадлежность маршруту; SHA-256 сверены с публичными метаданными PyPI. Wheel 62 574 байта, sdist 110 794 байта. Sdist только скачан, build/metadata hooks не запускались.
- Все три GET артефакта зарегистрированы в PostgreSQL, resolved/done/success; два явных HTTP UUID сопоставлены с БД. Для pip-загрузки проверена отдельная запись в изолированном временном окне. [Квитанции и stdout pip](package-evidence.json).
- Сохранён `pkg:pypi/requests@2.31.0`, шесть находок публичного OSV, отчёт №2878 и история политик. Это результат конкретного снимка фидов, не гарантия полного состава/безопасности архива.
- [Браузер](../gui-pypi-20261120-a/result.json): отчёт и PURL, настройки фида PyPI, статистика и планировщик; [отчёт](../gui-pypi-20261120-a/package-report.png), [Python-репозиторий и три попытки](../gui-pypi-20261120-a/pypi-repository.json). Настройки хранения восстановлены.

## Отказы и совместимость

[Контрольный PostgreSQL и OSV fixture](../functional/v13-pypi-check.log): wheel/build tags, нормализация, sdist zip/tar.gz, отрицательные имена/metadata/traversal, повторяемая миграция без изменения выключенного фида, UUID replay, vulnerability+MAL-ветки. Свежий кэш работает при недоступном источнике. Просроченный кэш при 503 не превращается в чистый результат: после трёх попыток состояние error; старые оценки и ответы фида сохранены. Retry-clock ускорялся только в одноразовой тестовой БД. Синтетический MAL-PYPI-FIXTURE в рабочую БД не попадал.

[Регрессия очереди/digest/auth](../functional/v13-ingress-digest-check.py.log), [npm служебные маршруты](../functional/v13-npm-readonly-routes.py.log), [signed redirect](../functional/v13-signed-redirect.py.log) пройдены на собранном образе. [Maven/npm](../functional/package-ingress-regression.json): 6/6. [OCI](../compat-v13-20261120/result.json): 2/2 полных pulls, правильные SHA-256/UUID/states, Trivy-проверок не добавилось при готовом digest-кэше. Миллион в этом цикле не повторялся.

## Настройки и границы

Новый фид `osv_pypi` выбирается в GUI; адрес задаётся PYPI_OSV_ENDPOINT, default https://api.osv.dev/v1/query. Кэш находится в PostgreSQL на шесть часов; задача osv-pypi проверяет до восьми активных просроченных записей раз в пять минут, backoff после ошибки — 30 минут, как у Maven/npm. OpenSSF использует MAL-записи того же ответа OSV. Миграция добавляет kind=pypi и настройку фида, сохраняя прежние данные. Пакетный worker имеет историческое имя osa-maven-worker и теперь обслуживает три пакетных экосистемы. Helper сначала ожидает готовность API и всех воркеров, затем обновляет входные Nginx.

Состав зависимостей wheel/sdist, PEP 517 build, локальные кэши pip и поиск неизвестного ВПО не покрыты этой приёмкой. Координаты получаются из filename, а не из полного анализа содержимого. Проверены live wheel+tar.gz; zip-sdist проверен парсером, не отдельной публичной загрузкой. Для продового репозитория адаптируйте имя во всех трёх map входного Nginx; пример GUI/стенда использует osa-cross-pypi.

## Повторение

```powershell
python benchmarks/nexus-k8s/pypi-nexus-check.py --run pypi-repeat-UNIQUE --version 2.31.0 --allow-warm
$env:OSA_GUI_URL='http://127.0.0.1:18585/'
node benchmarks/nexus-k8s/gui-ingress-check.cjs --artifact-run pypi-repeat-UNIQUE --purl-scheduler --statistics --trace-navigation
```

Первичная cold-проверка без --allow-warm требует ещё не закэшированную версию. Helper проверяет оба именованных kind-контекста, использует только тестовый Nexus и не перезаписывает существующий отличающийся upstream. Пароль не помещается в argv/логи и не отправляется в PyPI; для внешних metadata/artifact запросов используется отдельная anonymous session. [Runtime, миграция и зависимости](../functional/release-v13.json) сверены с исходниками.
