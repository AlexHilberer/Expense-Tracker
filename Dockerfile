# Single app image: built React UI + FastAPI API + job worker. Postgres is external (DATABASE_URL).

# ---- frontend build
FROM node:22-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- runtime
FROM python:3.11-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends poppler-utils imagemagick \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY taxonomy /app/taxonomy
COPY store_profiles /app/store_profiles
COPY --from=frontend /src/dist /app/frontend/dist

# non-root; the receipts volume is created owned by this user
RUN useradd --uid 1000 --create-home app && mkdir -p /data/receipts && chown app:app /data/receipts
USER app
ENV STORAGE_PATH=/data/receipts PYTHONUNBUFFERED=1
VOLUME /data/receipts
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# migrations, then API + in-process worker
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
