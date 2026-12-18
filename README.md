 gi# TradeBridge — Global Trade Intelligence & Buyer–Seller Platform (MVP)

Full-stack MVP scaffold derived from [Global Trade Intel.txt](./Global%20Trade%20Intel.txt), incorporating 2025–2026 India FTA updates, EU CBAM carbon costing, India Customs Act Section 135AA & DPDP Act compliance, and free trade-data API integration paths.

## Project Structure

- `backend/` — Python 3.10+ / FastAPI / Pydantic v2 / SQLAlchemy (SQLite for local MVP, Postgres-ready schema), managed with `uv` (`pyproject.toml`).
  - `app/services/opportunity_engine.py`: 3-pillar scoring (`Market Attractiveness`, `Trade Feasibility`, `Commercial Profitability`) + hidden-opportunity signal detectors (`HIGH_IMPORT_DEPENDENCY`, `IMPORT_PRICE_GAP`, `SUPPLIER_CONCENTRATION`, `DEMAND_ACCELERATION`, `TARIFF_ADVANTAGE`, `FTA_PENDING_UPSIDE`, `RE_EXPORT_HUB_CAUTION`, `CBAM_EXPOSURE`, `BUYER_DEMAND_SIGNAL`).
  - `app/services/landed_cost.py`: Incoterms 2020 (`EXW`–`DDP`) calculator without double-counting, separate recoverable VAT/GST tracking, preferential FTA validation, and EU CBAM (2026+ financial phase) carbon cost estimation.
  - `app/services/matching_engine.py`: Weighted 7-factor Trade Match Engine with hard certification filters + neutral negotiation counteroffer assistant that protects confidential seller floors.
  - `app/services/ai_advisor.py`: Grounded AI Trade Advisor backed by structured trade/tariff/RFQ queries.
- `frontend/` — Next.js 15 + TypeScript + Tailwind CSS desktop-first trade intelligence console (`Opportunity Engine`, `Landed Cost`, `2026 FTA & CBAM`, `Buyers & Trade Match`, `AI Advisor & Execution`).

## Running Locally

### 1. Backend (FastAPI)

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

API docs will be available at `http://127.0.0.1:8000/docs`.

Run tests:

```powershell
cd backend
uv run pytest -v
```

### 2. Frontend (Next.js)

```powershell
cd frontend
pnpm install
pnpm dev
```

Open `http://localhost:3000`. Next.js rewrites `/api/v1/*` to `http://127.0.0.1:8000/v1/*`.
