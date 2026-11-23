# Worker config validation — 23 ноября 2026

JVM prototype runtime проверяет lease, renewal interval и backoff до обращения к pool и claim. Ранее неверный backoff мог обнаружиться лишь при обработке ошибки, оставив job processing до expiry. Теперь запрещены bool вместо чисел, NaN/Infinity и значения вне диапазонов.

В контейнере без сети проверены 11 некорректных конфигураций с pool-sentinel: обращения к pool/claims отсутствовали. Disabled gate сохранён. Это проверка конфигурации, не новый worker restart или скан; рабочий v32 не менялся. Контейнер --rm завершён.
