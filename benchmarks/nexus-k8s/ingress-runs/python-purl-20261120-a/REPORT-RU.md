# Python-компоненты в OCI: сквозная приёмка

На работающей v10 без изменения приложения. linux/amd64 python:3.13-alpine разрешён в digest `sha256:d76f585fb0d5107dd47143da5e61554fd9cae656a30f3470f815cb8475769b6a` и все загрузки выполнялись по digest через входной Nginx и тестовый Nexus в другом kind-кластере.

- Два полных pulls: 12 HTTP, 33 884 574 байта, SHA-256 манифеста/конфига/слоёв проверены; 0 ошибок, потерь UUID, дублей и несоответствий конечных состояний. [Полная сверка](result.json).
- Реальный Trivy запущен один раз, повторная попытка использовала digest-кэш. 48 компонентов, включая 19 PyPI/Python-компонентов; 19 находок в сохранённом отчёте №2856. Числа относятся к конкретному digest и снимку фидов, не ко всем Python-образам.
- Для 19 PyPI PURL сохранены свежие ответы публичного OSV batch в PostgreSQL. Для образов эта ветка использует MAL-записи OpenSSF; уязвимости в итоговом отчёте предоставляет Trivy. Наличие CVE-advisories в сыром OSV-кэше не означает включение их в findings данной ветки. [Доказательства](purl-evidence.json).
- У одной реальной записи pip искусственно истёк срок на тестовом стенде. Под тем же advisory-lock выполнено действие штатного планировщика: public OSV ответил, обновлена 1 запись, used_at сохранён, версия и findings digest-результата не изменились. Это вызов штатного scheduled action вручную, а не ожидание шестичасового TTL. [Результат](live-refresh.json).
- [Браузер](../gui-python/result.json) подтвердил отчёт и все 19 PyPI PURL; [PyPI-таблица](../gui-python/python-packages.png), [инвентарь](../gui-python/python-inventory.png), [обновление и кэш](../gui-python/purl-scheduler.json) сохранены. Показан success «Обновлено PURL: 1», 19 свежих PURL. Настройки хранения после GUI-теста восстановлены.

Это расширение воспроизводимых сквозных проверок существующей обработки Python внутри OCI. Самостоятельный pip/PyPI proxy не добавлен. Приложение и схема не менялись; [сверка исходников v10](runtime-provenance.json). Новые .exe и JAR/npm маршруты сохраняются на том же образе. Миллион не повторялся. Пики CPU/RAM из короткого collector-прогона не используются как оценка мощности системы.

В start-ingress-load.py добавлены валидируемые --name и --digest, передаваемые существующему полному OCI-клиенту. Повторение на текущем immutable digest (уже будет warm):

```powershell
python benchmarks/nexus-k8s/start-ingress-load.py --run python-repeat-UNIQUE --count 2 --concurrency 1 --name library/python --digest sha256:d76f585fb0d5107dd47143da5e61554fd9cae656a30f3470f815cb8475769b6a
python benchmarks/nexus-k8s/collect-ingress-run.py --run python-repeat-UNIQUE
```

Для нового холодного контроля нужен другой реальный digest; существующие результаты ради этого не удаляются. Тег разрешён в контрольный digest один раз; это не гарантия неизменности самого тега в будущем.
