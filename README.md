# TradeBridge

TradeBridge helps a small exporter answer four questions: which country should I sell to, what duty applies, what will the shipment really cost, and is this buyer safe to deal with?

It uses official trade and tariff data, and every figure shows its source.

![A walk through the app: compare markets, work out a shipment's cost, check duty rates, browse offers and ask the advisor](docs/images/demo.webp)

<sub>The trade figures are real public data. The companies and offers are made up.</sub>

## What it does

- **Compare markets** by demand, duty and likely margin for any of 6,897 product codes.
- **Work out the full cost** of a shipment: freight, insurance, duty and tax.
- **Check duty rates and trade agreements** from UK, US, EU and World Bank sources.
- **Find buyers and suppliers**, ask for quotes and follow orders.
- **Screen companies** against the US, UN, UK and EU sanctions lists.
- **Get an alert** when a duty or a market changes.
- **Ask a question** and see the figures behind the answer.

It is still in development and not online. Some rates are averages or a few years old, so check them with a customs broker before you quote a price.

## Run it

You need Python 3.13 with [uv](https://docs.astral.sh/uv/), and Node.js with pnpm.

**1. The API**, on http://localhost:8000

```powershell
cd backend
uv sync
$env:TRADEBRIDGE_JWT_SECRET = python -c "import secrets; print(secrets.token_urlsafe(48))"
uv run alembic upgrade head
uv run python -m scripts.ingest_real_data   # countries, products, trade and tariffs
uv run uvicorn app.main:app --port 8000
```

**2. The website**, on http://localhost:3000

```powershell
cd frontend
pnpm install
pnpm dev
```

This uses a local SQLite file. For PostgreSQL and Redis, run `docker compose up -d` first and set `TRADEBRIDGE_DATABASE_URL` as shown in [`backend/.env.example`](backend/.env.example).

**Tests:** `uv run pytest` in `backend`, and `pnpm test:unit` or `pnpm test:e2e` in `frontend`.

## How it is built

| Part | Made with |
| --- | --- |
| `backend` | Python, FastAPI, SQLAlchemy, PostgreSQL or SQLite, Redis (optional) |
| `frontend` | Next.js, React, TypeScript, Tailwind CSS |

## More

- [Data sources](docs/DATA.md): where each number comes from, how to load it and what is missing
- [Running it](docs/OPERATIONS.md): login, permissions, alerts, payments and settings
