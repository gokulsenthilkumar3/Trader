# TradeBridge — Global Trade Intelligence & Buyer–Seller Platform (v0.2)

Full-stack TradeBridge platform aligned to [Global Trade Intel.txt](./Global%20Trade%20Intel.txt), upgraded for **P0/P1/P2 production readiness**:

- **Backend (`backend/`):** Python 3.13 + FastAPI + Pydantic v2 + SQLAlchemy 2.x + **Alembic** migrations + **PostgreSQL 18** (`psycopg`) support (with local SQLite fallback for zero-friction dev).
- **Frontend (`frontend/`):** **Next.js 16** (Active LTS) + React 19 + TypeScript + Tailwind CSS 4 + Zod.
- **Data Provenance & Versioning (P0/P2):** Every observation, tariff, and opportunity returns explicit `data_status` (`SEEDED_ILLUSTRATIVE` vs. `LIVE_INGESTED_OFFICIAL`), `source`, `source_updated_at`, and `HS2022` revision. Live ingestion (`POST /v1/ingestion/comtrade-preview`) stores raw payloads in `raw_ingestion_snapshots` and appends new `version` rows without overwriting historical data.
- **Security, Tenant Isolation & Audit (P1):** Organization-level tenant isolation (`X-Org-Id`, `X-Role`, `X-User-Id` OIDC-ready context) protects buyer RFQs/quotations/orders against BOLA/IDOR, hides `confidential_floor_price_usd` from all buyer responses, applies security headers + rate limiting, and writes immutable `audit_logs`.

## Running Locally

### Option A: PostgreSQL 18 + Redis (Production-Aligned)

```powershell
docker compose up -d
cd backend
$env:TRADEBRIDGE_DATABASE_URL="postgresql+psycopg://tradebridge:tradebridge_dev_password@localhost:5432/tradebridge"
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

### Option B: Quick Local Dev (SQLite)

```powershell
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

Run tests:

```powershell
cd backend
uv run pytest -v
```

### Frontend (Next.js 16)

```powershell
cd frontend
pnpm install
pnpm build
pnpm dev
```

Open `http://localhost:3000`. Next.js rewrites `/api/v1/*` to `http://127.0.0.1:8000/v1/*`.
