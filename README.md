# Expense Tracker

Self-hosted purchase history built from receipt photos and PDFs. Every receipt is read line by line, checked for
arithmetic consistency, matched to generic products and categories, and turned into a spending dashboard with
price history per product.

![Monthly analysis](docs/screenshots/analyse-month.png)

<p align="center">
  <img src="docs/screenshots/start-phone.png" width="30%" alt="Start page on a phone" />
  <img src="docs/screenshots/receipt-phone.png" width="30%" alt="Editing a receipt line on a phone" />
  <img src="docs/screenshots/analyse-phone.png" width="30%" alt="Weekly analysis on a phone" />
</p>

## Features

- **Capture:** photograph receipts or upload images and PDFs (HEIC, AVIF and multi-page files included). Uploads
  queue offline in the browser and are processed in the background with live progress.
- **Extraction:** OCR rows (Azure AI Document Intelligence) or the PDF text layer are read by an LLM with a strict
  JSON schema. Every line, discount and total keeps a reference to the OCR rows it came from.
- **Checks:** sum, per-VAT-rate totals, quantity × unit price, and an OCR cross-check that every amount appears in
  its source rows. Receipts that fail get a second reading from the image; open points go to review.
- **Review workspace:** the receipt image with highlighted rows next to editable lines, re-checked live while
  editing. Lines without a confident match, missing dates and possible duplicates are flagged.
- **Manual entry:** a short form for receipts without a photo: market, date, and per line a catalog product or a
  new product with its category. Lines left without a category are filed by the LLM.
- **Duplicates:** detected from fiscal (TSE) data, store, date and total, or identical lines, across all users.
- **Products and categories:** each line is matched to a generic product in a category tree. The LLM explores
  the catalog step by step with tools (outline a group, open a leaf's products, fuzzy search) instead of
  receiving all of it, so the prompt stays small as the catalog grows ([how it works](docs/matching.md)).
  Confirmed matches become aliases, so recurring items are filed without an LLM call. Pack sizes and weights give a price per
  kg, litre or piece.
- **Catalog assistant:** a chat that explores the catalog with the same tools, shows what it looked at, and
  proposes changes (new category, move or rename a product, reassign a line). Nothing is written until the
  proposals are applied.
- **Markets:** branches of a chain are grouped into one market, assigned automatically from store profiles.
- **Analysis:** week, month and year views with comparison periods, free date ranges by category or market, basket
  facts, weekday rhythm, cheapest market per product, and price history of a product or a whole category, before
  and after discounts. Tapping a market or category lists its receipts for the period, with the category's share
  of each.
- **Export:** CSV of lines, receipts, products and categories for any date range.
- **Accounts:** optional OpenID Connect login; every receipt shows who added it.
- **Mobile first:** every page works at 390 px width; phones and tablets share one touch layout, desktop starts at
  1280 px; dark theme; no external requests (fonts and icons are bundled).

| | |
|---|---|
| ![Free range by category](docs/screenshots/analyse-range.png) | ![Price history and insights](docs/screenshots/insights.png) |
| ![Receipt lines with products](docs/screenshots/receipt.png) | ![Catalog assistant](docs/screenshots/assistant.png) |
| ![Category tree](docs/screenshots/products.png) | ![Markets](docs/screenshots/markets.png) |

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React SPA<br/>(IndexedDB upload queue)"]
    end
    subgraph Container["App container"]
        API["FastAPI<br/>REST API + static UI"]
        W["Job worker<br/>(thread)"]
    end
    DB[("PostgreSQL 17<br/>data, job queue, OCR cache")]
    FS[("Receipt files<br/>(volume)")]
    OCR["Azure AI<br/>Document Intelligence"]
    LLM["Microsoft Foundry<br/>LLM (Responses API)"]

    UI -- "/api" --> API
    API --> DB
    API --> FS
    W -- "FOR UPDATE SKIP LOCKED" --> DB
    W --> OCR
    W --> LLM
```

Processing of one upload:

```mermaid
flowchart LR
    U[Upload] --> Q[Job queue]
    Q --> R{PDF with<br/>text layer?}
    R -- yes --> T[pdftotext]
    R -- no --> O[OCR rows<br/>deskew, split]
    T --> X[LLM extraction<br/>strict JSON schema]
    O --> X
    X --> C{Checks}
    C -- fail --> S[Second opinion<br/>from the image] --> C2{Checks}
    C -- ok --> M
    C2 --> M[Market + duplicates]
    M --> P[Product matching<br/>aliases, then LLM<br/>exploring the catalog]
    P --> D{Open points?}
    D -- no --> DONE[Dashboard]
    D -- yes --> REV[Review] --> DONE
```

- **Store knowledge is data.** Chain names, identifiers and layout notes live in `store_profiles/*.yaml`;
  verified receipts of the same chain are added to the prompt as examples. The extraction code has no
  chain-specific rules.
- **Catalog exploration.** Product matching and the assistant walk the catalog with `outline`, `products` and
  `search` tools (PostgreSQL `pg_trgm`); see [docs/matching.md](docs/matching.md) for the flow and an example.
- **Traceable decisions.** Every pipeline step (routing, prompts, checks, second opinion, market, matching) is
  stored per run and shown in the debug view of a receipt.
- **Catalog.** `taxonomy/categories.yaml` is the base category tree, synced on start; categories can also be
  created in the app. Products always sit in leaf categories.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Pillow, poppler-utils |
| Database | PostgreSQL 17 with pgvector (job queue via `SELECT … FOR UPDATE SKIP LOCKED`) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query and Router, Apache ECharts |
| AI services | Azure AI Document Intelligence (`prebuilt-read`), Microsoft Foundry (Responses API, structured output) |
| Auth | OpenID Connect (Authlib), signed session cookie |
| Delivery | Single Docker image (UI + API + worker), GitHub Actions deployment |

## Quick start

Requirements: Docker, an Azure AI Document Intelligence resource and a Microsoft Foundry model deployment.

```bash
cp .env.example .env                                   # fill in the endpoints and keys
docker compose -f docker-compose.dev-db.yml up -d      # PostgreSQL 17 + pgvector
docker compose -f docker-compose.yml -f docker-compose.with-dev-db.yml up -d --build
```

Open http://localhost:8000. Migrations run on start. To explore the dashboard without real receipts:

```bash
docker exec expense-tracker python -m app.cli demo        # 26 weeks of generated receipts
docker exec expense-tracker python -m app.cli demo --clear
```

## Configuration

All settings come from `.env` (see `.env.example`).

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection, e.g. `postgresql+psycopg://user:pass@host:5432/expenses` |
| `AZURE_DOCINT_ENDPOINT`, `AZURE_DOCINT_KEY` | Azure AI Document Intelligence resource |
| `LLM_ENDPOINT`, `LLM_API_KEY` | Responses API URL and key: Foundry directly, or the LiteLLM gateway (`http://host.docker.internal:8040/v1/responses` with the app's LiteLLM key). Document Intelligence (`AZURE_DOCINT_*`) always goes to Azure directly, because the app needs its native result with words and coordinates |
| `LLM_MODEL` | Model deployment used for extraction and matching |
| `LLM_FALLBACK_MODEL` | Optional model for the second reading (default: `LLM_MODEL`) |
| `LLM_REASONING_EFFORT` | Optional: `low`, `medium` or `high` |
| `STORAGE_PATH` | Directory for receipt files and rendered pages |
| `MATCH_AUTO_THRESHOLD` | Confidence above which a product match needs no review (default `0.85`) |
| `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI` | OpenID Connect login; login is enabled when `OIDC_ISSUER` is set |
| `SESSION_SECRET` | At least 32 random characters, required with login |
| `APP_PORT`, `APP_BIND` | Published port and bind address of the container (default `0.0.0.0:8000`) |
| `DEV_DB_*` | User, password, database, port and bind address of the development database |

## Development

```bash
# backend (system package: poppler-utils)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload                # API on :8000 with the worker thread

# frontend
cd frontend && npm install && npm run dev              # UI on :5173, proxies /api
```

| Task | Command |
|---|---|
| Backend tests | `cd backend && .venv/bin/pytest` (uses the database `<name>_test`; OCR and LLM are replaced by fakes) |
| Lint and type check | `cd frontend && npm run lint && npm run build` |
| Browser smoke test | `cd frontend && node e2e/smoke.mjs http://127.0.0.1:8000` (390 px layout, no external requests) |
| README screenshots | `cd frontend && node e2e/screenshots.mjs <url-of-an-app-with-demo-data>` |
| New migration | edit `backend/app/models.py`, then `.venv/bin/alembic revision --autogenerate -m "<message>"` |
| Re-run matching | `python -m app.cli rematch` |
| Re-file products after taxonomy edits | `python -m app.cli recategorize` |
| Evaluate the model against confirmed receipts | `docker compose -f docker-compose.eval.yml --profile eval run --rm eval evaluate --runs 3` on a copy of the database, see [docs/evaluation.md](docs/evaluation.md) |

## Deployment

`docker compose up -d --build` runs the app container against an external PostgreSQL given by `DATABASE_URL`.
Receipt files are stored in the named volume `receipts`; `taxonomy/` and `store_profiles/` are mounted read-only,
so edits apply without a rebuild. The included GitHub Actions workflow deploys every push to `main` through a
self-hosted runner.

## Database outages

When the connection to Postgres breaks or the server restarts after a crash, the worker looks once a minute, up to ten times, whether the database answers again (`db.wait_for_db`). It then repeats the step it was in. A job that was running when the database failed goes back to the queue without using up a try. Only after ten minutes without an answer does the step fail.

## Project structure

```
backend/
  app/                FastAPI app: API routers, services, matching, markets, stats, assistant, worker, CLI
  app/extraction/     pipeline: OCR client, PDF text layer, row model, prompt, checks, store knowledge
  alembic/            database migrations
  tests/              unit and API flow tests
frontend/
  src/pages/          start, analysis, receipts, review workspace, products and markets
  src/components/     shared UI: charts, pickers, upload queue, assistant panel
  e2e/                smoke test and screenshot script
taxonomy/             base category tree
store_profiles/       per-chain names, identifiers and layout notes
docs/screenshots/     README images (generated from demo data)
```

## Privacy

Receipts are stored in your own database and volume. Images and text are sent only to the Azure AI Document
Intelligence and Foundry resources configured in `.env`. The UI loads no third-party resources.

## License

MIT, see [LICENSE](LICENSE). Third-party components and a disclaimer are listed in [NOTICE](NOTICE).
To cite this project, use [CITATION.cff](CITATION.cff).
