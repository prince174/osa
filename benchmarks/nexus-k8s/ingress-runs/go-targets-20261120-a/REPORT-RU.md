# Trivy Target и кратность: приёмка v11

Развёрнут osa-proxy:ingress-digest-v11, manifest list `sha256:523cfe81cf27f9d04c0a961d4630af14bcae2f35af6d587b6be3901eb87032ef`.

## Изменение

Для нового Trivy JSON-анализа Target сохраняется в finding и inventory JSON, затем в PostgreSQL, неизменяемых версиях результата и API. Target отражает путь или системный контекст, переданный Trivy; привязка к OCI-слою этим не добавляется. GUI показывает Target, число исходных записей, уникальных сочетаний ID/тип/компонент/версия/источник и различных ID; инвентарь имеет исходное и уникальное количество.

Исходные строки не объединяются и не удаляются; семантика счётчиков сработавших политик и глобальной статистики сохранена. Для CycloneDX-only inventory или источника без Target поле остаётся неизвестным. Старым данным пути не приписываются.

## Контроли

- [Отдельный PostgreSQL и fixture](../functional/v11-trivy-targets.log): две одинаковые CVE/компонент-версии из разных Target сохранились как две записи с одним уникальным сочетанием. Проверены API, старые записи без Target, отсутствие изменения доказательств и CycloneDX-only совместимость. Синтетические записи существовали только в удалённой тестовой БД.
- Новый настоящий Go 1.25-alpine linux/amd64, digest `sha256:78c9e40f10516d7070156948a1747347cc5093022f06deeff3c9decd5faa3af7`: [2/2 полных pulls](result.json), 14 HTTP, 128778028 проверенных байт. Один Trivy, один reuse, 0 потерь/дублей/неверных digest и состояний.
- [Новый результат](inventory-evidence.json): 26 inventory-записей / 18 уникальных компонентов; 9 записей stdlib с одним PURL и девятью разными Target. 169 finding-записей / 49 уникальных сочетаний / 33 ID. Все Trivy findings и inventory имеют Target. Это другой digest/версия Go, не пересчёт прежнего результата с 954 строками.
- [Новый GUI](../gui-go-targets-20261120-a/result.json), [пути бинарников](../gui-go-targets-20261120-a/ecosystem-packages.png), [сводка](../gui-go-targets-20261120-a/image-report.png).
- Старый Go-результат: UUID версий, SHA-256 findings и inventory [до](../functional/v11-history-before.json) и [после](../functional/v11-history-after.json) совпали. GUI показывает 954/118/83 и отсутствие Target у всех 954 старых finding-записей: [снимок](../gui-go-purl-20261120-a-v11-legacy/image-report.png). Старый digest не пересканировался.
- [Maven/npm-регрессия](../functional/package-ingress-regression.json): 6/6; настройки хранения после GUI-проверок восстановлены.

[Девять runtime-файлов сверены](../functional/release-v11.json). Схема PostgreSQL, режим наблюдения, политики и маршруты не изменялись. Миллион не повторялся.
