# Anub'arak

Anub'arak регистрирует загрузки компонентов через Nexus, выполняет фоновый анализ и показывает инвентарь, находки и срабатывания политик в веб-интерфейсе. Основные сценарии — Maven/Gradle, npm и Docker/OCI. Сервис работает в режиме наблюдения: решение политики сохраняется в отчёте, автоматическая блокировка не включена.

## Устройство сервиса

- Прокси передаёт артефакты и регистрирует события загрузки.
- Постоянный дисковый журнал SQLite WAL принимает события и логи перед фоновой доставкой в PostgreSQL. UUID и уникальные ключи защищают от дублей при повторной доставке.
- PostgreSQL хранит события, историю состояний, результаты анализа, инвентарь, находки, политики, кэш фидов и состояние планировщиков.
- Воркеры получают задания через `FOR UPDATE SKIP LOCKED`: `stored → processing → done`. При ошибках предусмотрены ограниченные повторные попытки.
- Trivy анализирует OCI-образы по digest. Updater обновляет базы Trivy в постоянном томе, а воркеры используют готовые снимки без самостоятельного скачивания баз.
- Административный API и GUI работают на отдельном порту и требуют токен.

## Анализ и источники данных

Maven и npm проверяются по точным координатам и версии через OSV. Дополнительные обработчики входной регистрации поддерживают PyPI, Go, RubyGems, NuGet, Cargo и привязанные Composer dist-архивы; поддержка зависит от формата URL и конфигурации репозитория. Для OCI Trivy строит инвентарь и проверяет уязвимости ОС и поддерживаемых языковых компонентов. Известное ВПО определяется по сигналам OpenSSF Malicious Packages через OSV. Поиск нового ВПО в содержимом не реализован.

Ответы OSV кэшируются в PostgreSQL на шесть часов. Фоновые задачи каждые пять минут обновляют ограниченную порцию просроченных записей. При отказе источника старый кэш сохраняется; просроченный ответ не превращается в подтверждение безопасности. Уже сохранённые отчёты отражают состояние источников на момент анализа.

Результат OCI хранится по SHA-256 digest в `image_results`. Пока результат действителен, новая загрузка получает отдельное событие и оценку политики без повторного запуска Trivy. Ошибка сканирования не считается готовым результатом. Смена политики не требует повторного скана; обновление фидов само по себе не пересканирует действующий digest. Срок хранения и очистка настраиваются в GUI.

## Веб-интерфейс

- Сканы и отчёты: инвентарь, находки, срабатывания политик и ссылки на внешние карточки уязвимостей и ВПО.
- Репозитории: группировка по экосистеме и источнику, заданные маршруты и наблюдаемые загрузки.
- Воркеры: ручное управление и автоматическое масштабирование OCI-пула с заданным максимумом от 1 до 8.
- Статистика и топ-10: сканы, компоненты, образы, фиды, уязвимости и известное ВПО.
- Здоровье: CPU/RAM модулей за последнюю минуту и доступные метрики Kubernetes.
- Планировщики: обновления Trivy DB, Java DB и кэшей OSV/OpenSSF, время запуска, результат и следующая проверка.
- Настройки: выбор фидов, сроки хранения и именованные политики по тяжести уязвимости, известному ВПО или наличию конкретного ПО. Изменение правил создаёт новую редакцию политики.

## Запуск

```powershell
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
# Для первого запуска. Если .env уже существует, добавьте OSA_ADMIN_TOKEN в существующий файл.
if (!(Test-Path .env)) { Set-Content -Path .env -Value "OSA_ADMIN_TOKEN=$token" }
docker compose up -d --build
```

- GUI политик и результатов — http://127.0.0.1:18081/
- Proxy — http://127.0.0.1:18080/
- Для входа используйте `OSA_ADMIN_TOKEN` из локального `.env`. API GUI принимает `Authorization: Bearer <token>`. Токен хранится в сессии вкладки до выхода. Маршруты Maven и OCI обслуживают Nexus на отдельном порту.
- PostgreSQL хранит события, историю состояний, инвентарь, находки и редакции политики. GUI применяет текущую редакцию политики к сохранённым результатам.
- Порты опубликованы на loopback. GUI предназначен для локального оператора. Для сетевого размещения нужен аутентифицирующий reverse proxy и TLS. Задайте отдельные credentials PostgreSQL для рабочего размещения.
- Сеть Compose использует подсеть `10.239.107.0/24`. При конфликте задайте `OSA_SUBNET` в `.env`.

## Подключение действующего Nexus за Nginx

```text
CI / разработчики ──HTTPS──► Nginx ──► Nexus ──► OSA Proxy ──► внешние реестры
                                       │          │
                                       │          └─► PostgreSQL ──► воркеры OSV / Trivy
                                       └─► hosted-репозитории и локальный кэш
```

Anub'arak размещается на исходящем пути **Nexus → внешний реестр**. Nginx остаётся клиентской точкой входа в Nexus. В Nexus настраивается `Remote storage` для выбранных proxy-репозиториев. При переключении состава группы её URL, настройки клиентов и публикация во внутренние hosted-репозитории сохраняются. [Nexus за обратным прокси](https://help.sonatype.com/en/run-behind-a-reverse-proxy.html) · [Параметры репозиториев Nexus](https://help.sonatype.com/en/configurable-repository-fields.html)

### Развёртывание Anub'arak

1. Разверните Anub'arak по разделу [Kubernetes](#kubernetes) в отдельном namespace. Подготовьте постоянные тома PostgreSQL и Trivy, Secret с отдельным паролем БД и токеном GUI. Для пула OCI-воркеров на нескольких узлах используйте общий том Trivy с `ReadWriteMany`. Проверьте готовность подов и состояние баз во вкладке «Планировщики».
2. Выберите адрес Anub'arak, доступный **из процесса Nexus**. Если Nexus в том же Kubernetes-кластере, используйте Service `http://osa-proxy.osa.svc:8080`. Если Nexus на отдельном сервере или в другом кластере, опубликуйте порт артефактов через внутренний HTTPS Ingress или отдельный виртуальный хост Nginx, например `https://osa-upstream.example.internal`. Направьте этот хост на Service `osa-proxy:8080` с сохранением пути и query string, включая `/v2/` и URL-кодирование npm. Разрешите доступ с сети Nexus и проверьте доверие Nexus к сертификату внутреннего CA. Существующий виртуальный хост Nexus обслуживает клиентский трафик, а Service `osa-admin:8081` доступен операторам через отдельный защищённый маршрут или `port-forward`.
3. В `ConfigMap osa-config` задайте `NPM_PROXY_URL` равным полному адресу маршрута npm, доступному Nexus, например `http://osa-proxy.osa.svc:8080/npm` или `https://osa-upstream.example.internal/npm`. Anub'arak помещает этот адрес в `dist.tarball`. После изменения ConfigMap пересоздайте поды, которым передаются эти переменные. Для внешних источников установите `MAVEN_UPSTREAM`, `NPM_UPSTREAM`, `OSV_ENDPOINT` и `NPM_OSV_ENDPOINT` по политике сети. Для пакетной проверки OpenSSF в образах можно отдельно задать `OSV_BATCH_ENDPOINT`, например `https://api.osv.dev/v1/querybatch`. При пустом значении сохраняется прежний адрес `OSV_ENDPOINT` с суффиксом `batch`. Upstream должен вести к источнику артефактов: адрес Nexus, который сам обращается к Anub'arak, создаст цикл.
4. Проверьте исходящий доступ Anub'arak к Maven/npm и Docker Hub, воркеров к OSV и Docker Hub, updater к источникам баз Trivy. Учитывайте хосты перенаправлений при загрузке архивов и слоёв. Через Nexus доступны кэшированные артефакты, а новые загрузки зависят от доступности Anub'arak и upstream. Анализ идёт асинхронно в режиме наблюдения и не задерживает выдачу артефакта до вердикта.

#### Готовый виртуальный хост Nginx для двух кластеров

В кластере Anub'arak установите этот файл как `/etc/nginx/conf.d/osa-upstream.conf` отдельного Nginx Deployment. Подключите Secret TLS в `/etc/nginx/tls` и опубликуйте порт 443 через приватный LoadBalancer. DNS-имя `osa-upstream.example.internal` должно разрешаться из кластера Nexus в адрес этого балансировщика. В действующем клиентском Nginx сохраните маршрут `CI → Nexus`.

```nginx
log_format osa_artifacts '$remote_addr [$time_local] "$request_method $uri" $status $body_bytes_sent';

server {
    listen 443 ssl;
    server_name osa-upstream.example.internal;

    ssl_certificate     /etc/nginx/tls/tls.crt;
    ssl_certificate_key /etc/nginx/tls/tls.key;
    ssl_protocols       TLSv1.2 TLSv1.3;
    access_log          /var/log/nginx/access.log osa_artifacts;

    # Замените на фактический egress-адрес Nexus, видимый этому Nginx.
    allow 10.10.20.15/32;
    deny all;

    location / {
        proxy_pass http://osa-proxy.osa.svc.cluster.local:8080;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        proxy_connect_timeout 10s;
        proxy_read_timeout 120s;
    }
}
```

Формат access log сохраняет путь и статус без query string. Это убирает из журнала доступа параметры подписи npm-ссылок, сохраняя их в запросе к Anub'arak. Диагностические error logs Nginx регулируются отдельно.

Если балансировщик выполняет SNAT, ограничьте входящий трафик на балансировщике или межсетевом экране по адресу egress Nexus и настройте `allow` по фактическому адресу соединения. Для сохранения оригинального пути npm и `/v2/` используйте `proxy_pass` без URI и без `rewrite`. GUI на порту 8081 публикуется отдельно для операторов. Проверьте файл командой `nginx -t`; из сети Nexus запросите `https://osa-upstream.example.internal/healthz` и установите доверие к CA в JVM Nexus или через настройки доверенных сертификатов Nexus для этих репозиториев. [Документация proxy_pass](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass)

## Kubernetes

В [k8s.yaml](k8s.yaml) находятся Service для Nexus и администрирования, Deployments proxy и воркеров, PostgreSQL StatefulSet и PVC базы Trivy. Для kind PVC базы Trivy используется в режиме ReadWriteOnce, а OCI-поды и updater работают на одном узле. Для распределения по нескольким узлам нужен общий класс хранения ReadWriteMany. Доступ на запись в кэш получает updater.

1. Соберите образ и загрузите его в доступный кластеру registry. Для kind используйте `docker build --provenance=false -t osa-proxy:local .` и `kind load docker-image osa-proxy:local --name <cluster>`.
2. Создайте namespace и Secret. Ниже команды PowerShell для нового развёртывания. При повторном применении используйте действующий пароль БД.

```powershell
kubectl create namespace osa
$token = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$dbPassword = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$secret = @{
    apiVersion = 'v1'
    kind = 'Secret'
    metadata = @{name = 'osa-secrets'; namespace = 'osa'}
    stringData = @{
        OSA_ADMIN_TOKEN = $token
        POSTGRES_PASSWORD = $dbPassword
        DATABASE_URL = "postgresql://osa:${dbPassword}@osa-postgres:5432/osa"
    }
}
$secret | ConvertTo-Json -Depth 5 | kubectl apply -f -
```

3. Для kind примените `kubectl apply -f k8s.yaml`. Для другого кластера замените четыре ссылки `osa-proxy:local` на опубликованный тег перед применением.
4. Для входа в GUI запустите `kubectl -n osa port-forward svc/osa-admin 18081:8081`. Для постоянного доступа используйте TLS. Если Nexus в кластере, его upstream — `http://osa-proxy.osa.svc:8080/maven/` для Java и `http://osa-proxy.osa.svc:8080/` для Docker.
5. Для CPU/RAM pod установите Metrics Server или другой провайдер Metrics API. Без него вкладка показывает сигналы приложений и доступность PostgreSQL. [Kubernetes Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)

Масштаб, выбранный из GUI, хранится в Kubernetes Deployment. Если манифест управляется GitOps, настройте контроллер игнорировать `spec.replicas` у `osa-image-worker`, либо задавайте число реплик в Git.

## Режимы регистрации и зависимость от Anub'arak

При размещении Anub'arak на исходящем пути Nexus сервис видит обращения к upstream; выдача из кэша Nexus сама по себе новых событий Anub'arak не создаёт.

Для регистрации перед кэшем предусмотрен [strict-шаблон входного Nginx](deploy/nginx-osa-ingress.conf.template). Его `auth_request` ожидает сохранения события в Anub'arak до обращения к Nexus. Отказ Anub'arak или недоступный дисковый журнал прекращает запрос. Асинхронный анализ не устраняет эту синхронную зависимость регистрации.

Отдельный [шаблон прямого маршрута Nginx → Nexus](deploy/nginx-nexus-availability.conf.template) исключает синхронный вызов Anub'arak на входе. Он пишет локальный best-effort журнал; доставка этого журнала в Anub'arak не реализована. Если remote upstream Nexus направлен на Anub'arak, холодное скачивание по-прежнему зависит от неё.

## Постоянные данные

Compose использует постоянный том `spool_data`, Kubernetes — PVC `osa-spool`. Каталог задаётся через `OSA_SPOOL_DIR`; резерв свободного места — `OSA_SPOOL_RESERVE_BYTES` (по умолчанию 64 MiB). При исчерпании резерва новая запись отклоняется. SQLite WAL требует локальной POSIX-файловой системы; NFS/RWX для журнала не поддерживается. Потеря самого тома этой схемой не покрывается.

Уже работающий прокси при недоступной PostgreSQL сохраняет события в журнал. Новый процесс ожидает БД перед запуском HTTP. Журналы внешних Nexus и Nginx требуют отдельного сборщика.

## Документация

- [Инструкции и история реализации](docs/IMPLEMENTATION-HISTORY-RU.md)
- [Описание пилотов](docs/PILOTS-RU.md)
- [Нагрузочные испытания](docs/LOAD-TESTS-RU.md)
- [SLA: чек-лист, проблемы и результаты](docs/NEXUS-SLA-CHECKLIST.md)
- [Статус реализации](docs/STATUS-RU.md)
- [Интерактивная карта](docs/osa-pilots.html) и [схема draw.io](docs/osa-pilots.drawio)
- [История изменений](CHANGELOG.md)
