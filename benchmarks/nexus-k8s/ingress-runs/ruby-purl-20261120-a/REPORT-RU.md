# RubyGems внутри OCI: сквозная приёмка

На неизменённой v10 проверен linux/amd64 `ruby:3.3-alpine`, зафиксированный в digest `sha256:3b0927580e2d2ec4587172965b2f274f018b7188ea2a8c7a90611aa601bc4fcd`.

| Проверка | Результат |
|---|---|
| Полные OCI pulls через Nginx / тестовый Nexus | 2/2, 12 HTTP, 83 970 324 байта |
| Контроль содержимого | SHA-256 манифеста, конфигурации и слоёв совпали |
| PostgreSQL UUID / digest / stored+done | 0 потерь, дублей и несовпадений |
| Физический Trivy | 1, повторная попытка использовала digest-кэш |
| Инвентарь | 107 компонентов, включая 86 RubyGems PURL |
| Сохранённые находки | 3; malware-findings 0 |
| Публичный OSV batch | 86 свежих PURL-записей в PostgreSQL |
| GUI | Отчёт №2859, все 86 gem PURL найдены в DOM |

Числа относятся к конкретному образу и снимку фидов. Уязвимости предоставляет Trivy, ветка OSV/OpenSSF для образов использует MAL-записи. Нулевой malware-findings не гарантирует отсутствия неизвестного ВПО. Отдельный RubyGems/Bundler proxy в этом цикле не реализован.

[Полная сверка](result.json), [инвентарь и кэш](inventory-evidence.json), [GUI](../gui-ruby-purl-20261120-a/result.json), [RubyGems-таблица](../gui-ruby-purl-20261120-a/ecosystem-packages.png). Длительность клиента со сверкой — 13,525 с; это контрольный набор из двух pulls, не нагрузочный SLA. Ресурсные замеры короткие и выборочные.

Добавлен универсальный `oci-inventory-check.py`: он связывает успешный OCI-прогон с инвентарём выбранного PURL-типа, свежими ответами OSV, единственным digest-результатом, числом processing и API отчёта. `gui-ingress-check.cjs --oci-run RUN` открывает соответствующий отчёт и проверяет PURL-компоненты в браузере. Это расширение воспроизводимой проверки существующего сканера, не новая версия приложения.

```powershell
python benchmarks/nexus-k8s/oci-inventory-check.py --run ruby-purl-20261120-a --name library/ruby --digest sha256:3b0927580e2d2ec4587172965b2f274f018b7188ea2a8c7a90611aa601bc4fcd --purl-type gem
$env:OSA_GUI_URL='http://127.0.0.1:18582/'
node benchmarks/nexus-k8s/gui-ingress-check.cjs --oci-run ruby-purl-20261120-a --purl-scheduler --trace-navigation
```

Повторный вызов проверки читает сохранённый результат. Для новой загрузочной волны используйте новый run ID и параметризованный start-ingress-load.py; digest-кэш ради cold-теста не удаляется. Приложение, схема, политики наблюдения и остальные маршруты не менялись; [проверены хэши runtime](runtime-provenance.json). Миллион не повторялся.
