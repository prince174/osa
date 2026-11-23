# Передача причины отказа в штатный вывод Maven и npm

Проверено 19 ноября 2026 года на Nexus OSS 3.76.1, Nginx 1.28.3, Maven 3.9.16 с Java 17.0.20.1 и npm 10.9.9 с Node.js 22.23.5. Клиенты запускались в Kubernetes без TeamCity-обёрток и без дополнительных флагов отладки Maven.

Эксперимент использует отдельные `osa-denial-nginx` и `osa-denial-gateway` в тестовом кластере Nexus. Два фиксированных тестовых решения записаны в PostgreSQL кластера Anub'arak, затем переданы тестовому шлюзу через ConfigMap. Проверена доставка содержимого решения клиенту. Динамический запрос политик Anub'arak на каждый запрос артефакта этим экспериментом не реализован. Запуск реальной сборки на сервере TeamCity в эксперимент не входил.

| Сценарий | Результат |
| --- | --- |
| `mvn compile`, отказ зависимости проекта, подробная HTTP reason phrase | Вывод содержит компонент, CVE, политику и ID решения. Maven завершился с кодом 1. |
| `mvn compile`, обычная reason phrase `Forbidden`, подробный JSON в теле | Maven показывает компонент и `403 Forbidden`. Причина, политика и ID решения отсутствуют. |
| `npm pack`, подробная reason phrase и JSON | Все четыре поля в штатном выводе. npm завершился с кодом 1. |
| `npm pack`, обычная reason phrase и подробный JSON | Все четыре поля сохраняются благодаря JSON-телу. |
| Отказ зависимости самого Maven-плагина | В испытанном сценарии Maven сворачивает ошибку в `Failed to read artifact descriptor`. Полнота текста в обычном выводе не гарантирована. |
| Отказ upstream → Nexus → Nginx | Nexus вернул `404 Not Found` вместо исходного `403`, ID решения в теле отсутствовал. |

Проверенные решения:

- Maven — `org.apache.logging.log4j:log4j-core:2.14.1`, причина `CVE-2021-44228`, политика `TEST-deny-vulnerable`, ID `TEST-MAVEN-1`.
- npm — `lodash@4.17.20`, причина `GHSA-35jh-r3h4-6jhm`, политика `TEST-deny-vulnerable`, ID `TEST-NPM-1`.

Пример фактического стандартного вывода Maven:

```text
status code: 403, reason phrase: OSA_DENIED component=org.apache.logging.log4j:log4j-core:2.14.1 reason=CVE-2021-44228 policy=TEST-deny-vulnerable decision=TEST-MAVEN-1 (403)
```

Пример фактического вывода npm:

```text
npm error 403 403 Forbidden - GET http://osa-denial-nginx.osa.svc.cluster.local/repository/osa-cross-npm/lodash/-/lodash-4.17.20.tgz - OSA_DENIED component=lodash@4.17.20 reason=GHSA-35jh-r3h4-6jhm policy=TEST-deny-vulnerable decision=TEST-NPM-1
```

Оба JAR/tarball доступны через обычный Nexus с HTTP 200. Тестовый Nginx отклоняет их с HTTP 403 также при HEAD, Range и условном GET. Это подтверждает отказ перед кэшем Nexus. Локальный кэш Maven/npm на агенте данным HTTP-маршрутом не контролируется.

Проверка выполнена по HTTP/1.1. HTTP/2 не передаёт reason phrase, поэтому результат Maven нельзя переносить на него. Другие версии клиентов, Maven-транспорты и сворачивание ошибок плагинами требуют отдельной проверки.

Во время восстановления стенда обнаружено изменение IP kind-узла Anub'arak после перезапуска Docker. Тестовые Remote Storage, `NPM_PROXY_URL` и TLS-сертификат обновлены. Рабочее размещение должно использовать постоянное DNS-имя и приватный балансировщик.

## Артефакты и воспроизведение

- [Сводка проверок](summary.json), [HTTP-матрица](http-matrix.json).
- [Maven с подробной причиной](maven-detailed-reason.log), [Maven с обычным Forbidden](maven-standard-reason.log).
- [npm с подробной причиной](npm-detailed-reason.log), [npm с обычным Forbidden](npm-standard-reason.log).
- [Негативный сценарий зависимости Maven-плагина](maven-plugin-dependency.log).
- [Развёртывание отдельного тестового входа](../deploy-denial-test.ps1), [его Nginx-конфигурация](../denial-test.conf), [шлюз тестовых ответов](../denial-gateway.py).
- Команды клиентов — [Maven](../denial-maven.sh) и [npm](../denial-npm.sh).

При передаче `.sh` через PowerShell удаляйте CR на стороне Linux перед запуском, например `kubectl exec -i ... -- sh -c 'tr -d "\r" | sh'`. Тестовые команды проверяют ненулевой exit code клиента, поэтому успешное завершение проверяющего скрипта означает ожидаемый отказ загрузки.
