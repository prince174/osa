# JVM-прототип: реальный kill/restart worker и автоматическое продление lease

21 ноября 2026. Добавлен `prototypes/jvm_worker_runtime.py`: один claim с фоновой проверкой/renew lease, отменой workflow при утрате аренды и fail/backoff после исключения. Runtime выключен по умолчанию и не зарегистрирован как роль рабочего Anub'arak v32. Для выполнения и renewal требуются отдельные соединения pool (минимум 2).

Проверка `python benchmarks/nexus-k8s/jvm-restart-check.py` создала свои PostgreSQL и worker-контейнеры. Использованы синтетические metadata/ingress receipts и заранее записанный inventory/feed cache. Любые HTTP GET/POST запрещены тестовым session. Реальных Nexus/OSV-загрузок и рабочих событий в этом цикле не было.

## Подтверждено реальными процессами

1. Первый worker-контейнер дошёл до hook перед commit: snapshot/link уже записаны внутри транзакции, но не видны другим соединениям.
2. Он оставался в этом состоянии более 3 секунд при исходном lease=2 секунды. Lease оставалась действующей, attempt=1 — отдельное соединение автоматически продлевало её каждые 0,25 секунды.
3. Собственный worker реально завершён `docker kill --signal KILL`, exit code **137**. PostgreSQL осталась работать. Незакоммиченные snapshot/link откатились: 0/0.
4. Запущен новый worker-контейнер. Без SQL-изменения lease_until он дождался естественного истечения аренды и получил attempt=2, затем атомарно сохранил snapshot/link и done. Ровно 1 snapshot / 1 link.
5. Для второго задания отдельный worker получил контролируемое исключение перед commit. Runtime автоматически откатил workflow и записал retry/backoff, state=stored. Новый процесс обработал задание на attempt=2 после доступности.
6. Финал: два PG jobs done, у каждого attempts=2; ровно 2 snapshots / 2 links. Дубликатов доказательств нет. Worker-контейнеры и собственная PostgreSQL удалены после проверки меток, рабочие PVC сохранены.

Runtime проверяет результат задачи при гонке completion/renew, отменяет незавершённый workflow при утрате lease и не пытается сохранять failed state чужим token. При недоступности БД после ошибки возвращается deferred: обработку должен восстановить следующий claim после expiry. Последний сценарий здесь ещё не испытывался.

## Границы

Это перезапуск собственного worker-процесса/контейнера с уже сохранёнными PG jobs, **не остановка всего PostgreSQL и не перезагрузка хоста**. WAL producer/reopen ранее проверены отдельно; общий restart producer+worker+PostgreSQL ещё не выполнен. Worker работал на cache hit, поэтому kill во время тяжёлого ZIP parse здесь не проверялся.

Нет подключения к штатному scheduler/queue v32, main API/GUI, Kubernetes deployment или массовой нагрузки. CLI теста ожидает доступное задание в ограниченном цикле; это не установленный daemon. Whole-PG outage, poison-job isolation, job/history retention и expired UUID semantics остаются до релиза. Корпоративный контур не затронут.

[Результаты и конечные PG-состояния](result.json) · [Список удалённых собственных контейнеров](cleanup.json)
