# Проверка конфигурации JVM limits — 23 ноября 2026

Limits теперь отклоняет отрицательные значения, bool, float и None до загрузки/создания subprocess. Отрицательный размер read может означать чтение всего потока, поэтому такой параметр не должен попадать в child parser. Нулевые бюджеты сохранены: они используются для намеренного partial/cache-key тестирования.

Локально прошли 28 отрицательных/type cases и прежний stdlib hostile ZIP/parser regression. Доказательства: result.json и parser-regression.json. Это проверка конфигурации прототипа, не новый скан.

Docker Desktop Linux Engine недоступен (отсутствует named pipe dockerDesktopLinuxEngine). PostgreSQL/Kubernetes/Nexus и subprocess-контейнерная регрессия в этом цикле не выполнялись; Docker автоматически не запускался. Рабочее состояние v32 сейчас не проверено, развёртывания не менялись.
