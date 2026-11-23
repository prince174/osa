# JVM runtime: отказ БД до claim — 23 ноября 2026

Первоначальный acquire/claim теперь ограничен 5 секундами и обрабатывает ошибки соединения как state=deferred. Ранее этот участок находился вне error handling runtime и мог завершать вызов исключением до запуска workflow. Незавершённый claim при неопределённом исходе по-прежнему защищён lease/reclaim.

В контейнере без сети проверена controlled ConnectionRefusedError при acquire: deferred возвращён без запуска задания. Прежние 11 configuration cases и disabled gate прошли. Это инъекция ошибки pool, не новый тест физической остановки PostgreSQL; служба supervisor/reconnect loop не добавлена. Рабочий v32 не менялся.
