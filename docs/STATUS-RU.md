# Готовность OSA Proxy — сводка 23 ноября 2026

Последний зафиксированный проверенный релиз тестового стенда — **v32**. Эта сводка не является текущей health-проверкой Kubernetes/Nexus. Автоматические циклы после него развивали отдельный JVM-прототип; новый production worker не выпускался.

## Что можно считать подтверждённым

Обычная Maven WAR-загрузка зарегистрирована v32 в PostgreSQL, корневой scan завершён. Отдельный nested JVM workflow прошёл реальную загрузку через тестовый Nginx/Nexus, digest-проверку, изолированный parser, собственную PostgreSQL, OSV и отдельный viewer: 67 PURL, 16 находок, 12 JAR без координат. Эти числа относятся к указанной приёмке, не к свежему скану сегодня.

В своём стенде проверены worker SIGKILL/replacement, stop/start всей своей PostgreSQL, FULL-WAL доставка, lease/fencing/retry, poison jobs и quarantine. Не следует переносить эти результаты на корпоративный контур или считать ими доказанными нагрузку/отказоустойчивость будущего основного worker.

## Что ещё не готово к включению

- Nested-анализ не подключён к штатной очереди/worker v32 и основному GUI.
- Нет завершённой production migration и общего producer/WAL wiring для нового пути.
- Job/history retention и expiry/tombstones для business request UUID требуют отдельной политики; quarantine WAL tombstones решают другую задачу.
- Новые cleanup/helper flags выключены по умолчанию; CLI тесты не являются установленным scheduler.
- Не закрыты нагрузка длинных транзакций, масштабирование, операторский аудит/redrive и жизненный цикл metadata tombstones.
- У 12 JAR координаты неизвестны: partial нельзя трактовать как отсутствие уязвимостей.

## Доказательства

- [Реальный Nexus → отдельный nested GUI](../benchmarks/nexus-k8s/ingress-runs/jvm-linked-nexus-20261121-b/REPORT-RU.md)
- [Реальный restart worker](../benchmarks/nexus-k8s/ingress-runs/jvm-real-restart-20261121-a/REPORT-RU.md)
- [Остановка всей своей PostgreSQL](../benchmarks/nexus-k8s/ingress-runs/jvm-pg-outage-20261121-a/REPORT-RU.md)
- [Poison job isolation](../benchmarks/nexus-k8s/ingress-runs/jvm-poison-fixed-20261121-b/REPORT-RU.md)
- [Quarantine purge/tombstones](../benchmarks/nexus-k8s/ingress-runs/jvm-quarantine-purge-20261122-b/REPORT-RU.md)
- [Последняя lease-регрессия](../benchmarks/nexus-k8s/ingress-runs/jvm-renew-monotonic-20261123-a/REPORT-RU.md)

Исходная история изменений сохранена в README. Корпоративный Nexus вне автоматических изменений.
