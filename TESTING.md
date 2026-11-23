# Автотесты

## Изолированная регрессия текущего кода

```
docker build -t osa-proxy:autotest-current .
python tests/run_checks.py
```

Runner выполняет 21 проверку с отдельной временной PostgreSQL для каждой. Проверяется текущий Docker build, не ранее выпущенный v32. Затрагиваются Maven/digest/retention/policies/auth, Cargo/Composer/Gem/Go/NuGet/PyPI, репозитории, JVM queue/leases/WAL/quarantine/API и сохранение доказательств. Список CHECKS в runner является точным перечнем покрытия. Это не заявление о 100% branch coverage.

Каждая проверка сохраняет лог; summary.json содержит итог. Runtime .env не используется. Тестовые токены фиктивные. Удаляются только собственные контейнеры с проверкой метки. Основные kind-кластеры и корпоративный Nexus runner не изменяет.

Одна проверка: `python tests/run_checks.py --only repository-inventory-check`.

## Отдельные уровни

Browser/Nexus, реальные публичные фиды, SIGKILL/restart, полная остановка PostgreSQL и миллионные стресс-прогоны требуют отдельных команд из benchmarks/nexus-k8s и соответствующих стендов. Они не запускаются автоматически в CI. Сохранённые исторические результаты не заменяют их новый прогон на текущем build. Сканы Trivy реальных новых digest также не равны stress reuse.

Первый локальный общий запуск выявил отсутствие fixture admin token для repository-inventory-check в новом runner. Runner исправлен, проверка повторно прошла; остальные проверки текущего набора прошли. Логи в test-results не публикуются автоматически в Git; CI сохраняет их artifact.

## История и публикация

До этого запуска локальная папка не была Git checkout, удалённый репозиторий был пуст. Первые коммиты фиксируют импорт текущего состояния логическими блоками, а не вымышленную историю всех прежних правок. Полные тяжёлые raw client receipts .gz остаются локально; отчёты, JSON-доказательства и скриншоты публикуются отдельно от секретов. .env, ключи, SQLite и локальные test-results исключены.

Дополнительно: `python tests/static_checks.py`, `python tests/run_pure.py`, `python tests/nexus_sla_faults.py --availability-template`. Последний тест использует настоящий Nginx и synthetic Nexus fixture; он не заменяет real Nexus warm/cold/TLS/cluster outage matrix. CI запускает все три уровня.
