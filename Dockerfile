FROM aquasec/trivy:0.69.3 AS scanner
FROM python:3.13-slim
WORKDIR /app
COPY --from=scanner /usr/local/bin/trivy /usr/local/bin/trivy
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home osa && install -d -o osa -g osa /home/osa/.cache/trivy
RUN install -d -o osa -g osa /trivy-db /var/lib/osa-spool
COPY osa.py operations.py trivy_cache.py db_logging.py durable_spool.py image_store.py ingress.py schema.sql index.html ./
COPY repository_projection.py repository_projection.sql ./
USER osa
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "osa.py"]
