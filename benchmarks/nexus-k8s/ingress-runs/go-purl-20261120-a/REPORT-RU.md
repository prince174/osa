# Go-binary внутри OCI: приёмка и кратность находок

На неизменённой v10 проверен linux/amd64 `golang:1.24-alpine`, digest `sha256:757779acac4af1b349a20f357c7296097b4a0b89da4ad0e370b339060077282a`.

- Два полных pulls через входной Nginx и тестовый Nexus: 14 HTTP, 166 581 622 байта, SHA-256 манифеста/конфига/слоёв совпали.
- Оба UUID, digest и состояния PostgreSQL сверены: 0 потерь, дублей и несовпадений. Один настоящий Trivy, одна повторная попытка использовала digest-кэш.
- Инвентарь: 37 записей, из них 20 записей Go stdlib v1.24.13. Это один уникальный PURL `pkg:golang/stdlib@v1.24.13`, а не 20 различных библиотек.
- Для этого PURL сохранён свежий ответ публичного OSV batch. В этой ветке образов из OSV/OpenSSF используются MAL-записи; уязвимости в findings предоставляет Trivy. Malware-findings в контроле 0 — это не гарантия отсутствия ВПО.
- Отчёт №2862 открыт в браузере, все Go PURL проверены в DOM; сохранены [GUI](../gui-go-purl-20261120-a/result.json) и [таблица](../gui-go-purl-20261120-a/ecosystem-packages.png).

## Повторения в инвентаре и находках

Сохранено 954 строки findings, 118 уникальных сочетаний ID/тип/компонент/версия/источник, 83 различных ID. 954 не означает 954 разные уязвимости. В текущем преобразовании Trivy теряется Target, поэтому одинаковые записи stdlib нельзя связать с отдельными путями в GUI. [Кардинальность](finding-cardinality.json) и [универсальная сверка](inventory-evidence.json) фиксируют разницу. В `oci-inventory-check.py` добавлены unique_ecosystem_purls, ecosystem_package_occurrences, unique_component_advisories и distinct_advisory_ids; исторические findings не переписывались. Сохранение Target и различение кратности в продуктовых отчётах вынесены в приоритетный TODO.

## Границы

Проверен Go stdlib в бинарных файлах официального SDK-образа, не самостоятельный GOPROXY и не сторонние Go-модули. [Результат клиента](result.json), [runtime v10](runtime-provenance.json). Клиент завершился со сверкой за 17,805 с; это контроль, не нагрузочный SLA. Миллион не повторялся. Приложение, схема и политики наблюдения не менялись.

```powershell
python benchmarks/nexus-k8s/oci-inventory-check.py --run go-purl-20261120-a --name library/golang --digest sha256:757779acac4af1b349a20f357c7296097b4a0b89da4ad0e370b339060077282a --purl-type golang
$env:OSA_GUI_URL='http://127.0.0.1:18582/'
node benchmarks/nexus-k8s/gui-ingress-check.cjs --oci-run go-purl-20261120-a --purl-scheduler --trace-navigation
```
