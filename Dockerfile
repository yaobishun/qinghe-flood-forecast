FROM python:3.13-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements-runtime.txt .
RUN pip install --no-cache-dir --timeout 90 -r requirements-runtime.txt
RUN useradd --create-home --uid 10001 qinghe && mkdir -p /app/runtime && chown qinghe /app/runtime
COPY contracts contracts
COPY qinghe qinghe
COPY data data
COPY configs configs
FROM base AS model
COPY model-service model-service
USER qinghe
CMD ["uvicorn","model-service.app:app","--host","0.0.0.0","--port","8101"]
FROM base AS web
COPY backend backend
COPY tests/golden tests/golden
USER qinghe
CMD ["uvicorn","backend.app:create_app","--factory","--host","0.0.0.0","--port","8000"]
