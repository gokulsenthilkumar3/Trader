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


## Real data and real login

**Data.** `uv run python -m scripts.ingest_real_data` loads only real reference data: World Bank / UN Comtrade countries and HS2022 nomenclature, multi-year Comtrade trade flows, live FX rates, FTAs and tariffs. It creates no companies, listings, RFQs, orders or users. To load the fictional demo tenants too, add `--demo`. Set `TRADEBRIDGE_DEMO_PASSWORD`, or a random password is printed once.

**Login.** The API defaults to `TRADEBRIDGE_AUTH_MODE=jwt_strict`:

- Set `TRADEBRIDGE_JWT_SECRET` to a random string of 32+ characters. The API refuses to start without one.
- Users sign up at `POST /v1/auth/register`, which creates a new organization, and sign in at `POST /v1/auth/login`. Passwords are PBKDF2-hashed and repeated failed logins are throttled.
- Registration can no longer join an existing organization. That needs an invitation flow, which is not built yet.
- `demo_headers` mode and the dev `/auth/token` endpoint are for local development only.

## Full global trade coverage (no API key)

`scripts/ingest_baci.py` loads CEPII BACI, the reconciled UN Comtrade dataset: every country and all 6,897 HS6 codes, bilateral, for 2022 to 2024. The data is free and needs no key.

1. Download `BACI_HS22_V202601.zip` (about 300 MB) from https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37 and cite Gaulier & Zignago (2010).
2. Run `uv run alembic upgrade head`, then `uv run python -m scripts.ingest_baci --zip <path>`. It takes about 10 minutes and the SQLite file grows to about 2.5 GB. Use PostgreSQL for production.

BACI reports weight, not units, so unit prices are shown per kg unless a product's unit weight is known. Flows under $100k are not stored and count as "no meaningful trade". Rows from other sources are never overwritten.
