# JVM: сквозная приёмка через тестовый Nginx/Nexus и отдельный viewer

21 ноября 2026. Новый режим: `python benchmarks/nexus-k8s/jvm-gui-check.py --run NEW-RUN --nexus`.

Проверенный путь: клиент прототипа → тестовый Nginx:31550 → Nexus osa-cross-maven → проверка SHA-256 → отдельный parser process → inventory в своей PostgreSQL → OSV → immutable snapshot → token-auth API → GUI. Это новая загрузка и новый анализ, не импорт готового отчёта.

Apache Wicket wicket-examples 9.18.0 WAR, 32 322 443 байта; ожидаемый SHA `74c3a02ad451a600844278b46f48a726feb7980b8dbdb6bb64724f0fdb41bf35` проверен до разбора. HTTP 200 и X-OSA-Registration-Status=204. Receipt UUID `bcd98205-ea4a-3c23-6477-dc61a62e87ca` независимо сверен с PostgreSQL действующей тестовой Anub'arak v32: ровно одна привязка Maven с нужными координатами, event done/success и корневой scan №3604 done. UUID заголовка в hex-форме и UUID БД в форме с дефисами сравниваются как UUID, а не как строки.

В новой отдельной БД digest отсутствовал: выполнены download и parse, inventory_reused=false, historical_replay=false. Свежий вложенный анализ: 67 подтверждённых PURL, 16 advisory-находок, 0 ошибок PURL, 12 JAR без координат; итог partial. Inventory, OSV cache и snapshot записаны в своей PostgreSQL. Snapshot UUID `6f06012c-1ad9-4c7b-b5b6-27f25a055ce1` показан в браузере с теми же 67/16/12/0, путями и 16 безопасными OSV-ссылками. Проверены токен, ошибки UUID, отсутствие browser token storage и отдельный synthetic XSS fixture; скриншот просмотрен.

Собственные PostgreSQL/API контейнеры подключались к тестовой Docker kind network; viewer опубликован только на loopback. Они удалены, порт закрыт; существующий браузер не перезапускался, исходная вкладка восстановлена. Существующие Kubernetes workloads/PVC и режим наблюдения не менялись. Корпоративный контур не затронут.

## Границы

Работающий v32 зарегистрировал обычную загрузку и корневой Maven scan. **Вложенные 16 находок получены отдельным прототипом, не его штатным worker.** Отчёт отображался в отдельном временном viewer, не в основном index.html. Корреляция ingress UUID со snapshot пока в acceptance-артефактах, не production FK/queue.

Нет автоматического назначения nested scan из рабочей очереди, нового worker-релиза, JVM retention controls в основном GUI или нагрузочной оценки длинной транзакции. Один WAR — не стресс-тест. Исторический просмотр не гарантирует текущую свежесть фидов; полнота остаётся unknown из-за 12 JAR без координат. Следующий этап: gated worker/queue/schema, долговечная UUID-связь, основной API/GUI, expired UUID semantics и WAL/отказы до выпуска.

[Корреляция](acceptance.json) · [Новый workflow и receipt](workflow.json) · [Регистрация в PostgreSQL v32](ingress-db.json) · [Браузер](result.json) · [Скриншот](report.png) · [Очистка](cleanup.json)
