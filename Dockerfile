# syntax=docker/dockerfile:1

# --- Stage 1: build the frontend into static files ---
FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Stage 2: Python runtime serving the API and the built frontend ---
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/invoiceflow.db \
    STATIC_DIR=/app/static
WORKDIR /app

COPY backend/ /tmp/backend/
RUN pip install --no-cache-dir /tmp/backend && rm -rf /tmp/backend

COPY --from=frontend-build /frontend/dist ./static

RUN useradd --create-home appuser && mkdir /data && chown appuser /data
USER appuser

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
