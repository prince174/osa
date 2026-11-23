# Строгая форма quarantine cursor — 23 ноября 2026

Исправлен разбор cursor: JSON должен быть массивом из двух строк, а не объектом. Ранее Python unpack мог принять два ключа JSON-объекта за timestamp и WAL ID. Теперь такой объект получает HTTP 400 до запроса страницы.

На отдельной PostgreSQL/TestServer прошли новый malformed-object контроль и полная прежняя проверка 205 записей: keyset pagination, auth, ACK, отсутствие raw payload, integrity и read-only. Свои контейнеры удалены. Рабочий v32/API/GUI не менялись, новых сканов нет.
