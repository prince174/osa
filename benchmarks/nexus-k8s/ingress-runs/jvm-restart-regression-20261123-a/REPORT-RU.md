# Повторяемая container restart-регрессия — 23 ноября 2026

Restart helper получил --run с проверкой идентификатора и отказом перезаписывать существующий evidence-каталог. Это позволяет повторять проверку на текущем prototype-коде, сохраняя прежние доказательства.

Новый прогон после изменений renewal/config/preclaim: реальный SIGKILL своего worker (137), rollback незакоммиченных данных, replacement на attempt=2 без дублей, продление lease дольше исходного срока и retry/backoff прошли. Финал — 2 done jobs/2 snapshots/2 links. Результат и cleanup.json сохранены, свои контейнеры удалены.

Данные synthetic/cache-hit; реальный Nexus/OSV и остановка всей PostgreSQL не участвовали. Рабочие v32/Kubernetes/GUI не менялись. Команда: python benchmarks/nexus-k8s/jvm-restart-check.py --run NEW-RUN.
