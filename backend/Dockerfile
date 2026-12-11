# syntax=docker/dockerfile:1
# Production image of the FastAPI backend. Runs as a non-root user; migrations run via `docker-entrypoint.sh migrate`
# (the one-shot "migrate" service in docker-compose.prod.yml), the server via `serve` (default).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
# Download and verify the OCR models during the build, so the server never fetches them at runtime.
RUN python -m app.services.ocr --warm
RUN useradd --create-home --uid 10001 appuser \
 && mkdir -p /data/storage \
 && sed -i 's/\r$//' docker-entrypoint.sh && chmod 0755 docker-entrypoint.sh \
 && chown -R appuser /app /data
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["serve"]
