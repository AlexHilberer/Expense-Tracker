# Expense Tracker

Personal purchase history from receipt photos: photo → OCR (Azure Document Intelligence, free tier) → LLM
(Foundry) → checks → products & categories → dashboard. Spec and decisions: [`SYSTEM_SKETCH.md`](SYSTEM_SKETCH.md).

```
backend/          FastAPI + SQLAlchemy + Alembic, extraction pipeline, Postgres job worker, tests
frontend/         Vite + React + TS + Tailwind + TanStack Query/Router + ECharts
taxonomy/         categories.yaml – edit freely (stable ids), synced into the DB on start
store_profiles/   per-chain hints as data (optional; generic rules work without)
research/         extraction lab (experiments behind the design)
```

## Development

```bash
cp .env.example .env                                   # fill in keys
docker compose -f docker-compose.dev-db.yml up -d      # Postgres 17 + pgvector

cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # + system: poppler-utils
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload                # API :8000 (+ worker thread)

cd ../frontend && npm install && npm run dev           # UI :5173 (proxies /api), reachable in the LAN
```

Tests:
```bash
cd backend && .venv/bin/pytest            # unit + API flow tests on database <name>_test (create it once:
                                          #   docker exec expense-tracker-dev-db createdb -U expenses expenses_test)
cd frontend && npm run build && node e2e/smoke.mjs http://127.0.0.1:8000   # browser smoke test (built UI)
```
Flow tests replace OCR/LLM by fakes (free, deterministic). The smoke test needs a running app with some receipts.

## Container

One image (`Dockerfile`): built UI + API + worker, non-root, health check, migrations on start. Postgres stays
external. Receipt files live in a volume; `taxonomy/` and `store_profiles/` are mounted (edits apply without a
rebuild: taxonomy on restart or `POST /api/taxonomy/sync`).

```bash
# local, against the dev DB and ./data/receipts (same data as the non-container setup)
docker compose -f docker-compose.dev-db.yml up -d
docker compose -f docker-compose.yml -f docker-compose.with-dev-db.yml up -d --build    # http://localhost:8000

# home server: DATABASE_URL in .env must point to the external Postgres (reachable from the container,
# not "localhost"); receipts go into the named volume "receipts"
docker compose up -d --build                                                            # http://<server>:8000

docker logs -f expense-tracker        # API + worker log
docker compose down                   # stop (data stays in the DB and the volume)
```
`APP_PORT` / `APP_BIND` in `.env` change the published port (default `0.0.0.0:8000`, i.e. reachable in the LAN).
