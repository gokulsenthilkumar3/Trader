# Running TradeBridge

Login, permissions, alerts and the settings that control them.

## Real data and real login

**Data.** `uv run python -m scripts.ingest_real_data` loads only real reference data: World Bank / UN Comtrade countries and HS2022 nomenclature, multi-year Comtrade trade flows, live FX rates, FTAs and tariffs. It creates no companies, listings, RFQs, orders or users. To load the fictional demo tenants too, add `--demo`. Set `TRADEBRIDGE_DEMO_PASSWORD`, or a random password is printed once.

**Login.** The API defaults to `TRADEBRIDGE_AUTH_MODE=jwt_strict`:

- Set `TRADEBRIDGE_JWT_SECRET` to a random string of 32+ characters. The API refuses to start without one.
- Users sign up at `POST /v1/auth/register`, which creates a new organization, and sign in at `POST /v1/auth/login`. Passwords are PBKDF2-hashed and repeated failed logins are throttled.
- Registration can no longer join an existing organization. The organization owner invites teammates from the Integrations page (`POST /v1/team/invitations`), and the emailed link lasts 7 days.
- Sessions are revocable: `POST /v1/auth/logout` and `/auth/change-password` invalidate every token for the user, `/auth/refresh` renews one, and `/auth/password-reset/*` plus `/auth/verify-email` use single-use signed links. Set `RESEND_API_KEY` (and optionally `TRADEBRIDGE_MAIL_FROM`) to deliver them; without it, strict mode logs only that a mail was not sent, and dev mode logs the link.
- A new company is `pending_kyb`. It can browse, but RFQs, quotations, listings and purchase orders need `verified_kyb`, which only a platform admin can grant (`POST /v1/companies/{id}/verify`).
- The login throttle and the API rate limiter use Redis (`TRADEBRIDGE_REDIS_URL`) when it is reachable, so several workers share their counts; otherwise they count in process memory. Behind a reverse proxy set `TRADEBRIDGE_TRUST_PROXY_HEADERS=1` so the client IP comes from `X-Forwarded-For`; with several workers, put a shared rate limiter in front.
- Demo data is `app/data/demo/demo_dataset.json`, validated by `app/services/demo_data.py`, and every demo company is flagged `DEMO_FICTIONAL`.
- `demo_headers` mode and the dev `/auth/token` endpoint are for local development only.

## Alerts

`GET/POST/DELETE /v1/alerts` (also on the Integrations page): notify when the duty for a lane falls below or rises above a threshold, when a market's imports pass a USD threshold, or when a country's restriction status changes. The API re-checks every rule in the background each `TRADEBRIDGE_ALERT_CHECK_MINUTES` (default 60; 0 turns it off), and opening the list checks them right away. Each trigger is delivered once, even with several API processes: always as an in-app notice, plus an email if the rule asks for one. A failed email is logged and not retried. Run `uv run alembic upgrade head` when updating; the API needs the new `alert_rules.checked_at` column.

## Trade advisor and the LLM

The advisor always answers from structured records (rankings, tariffs, agreements, open RFQs). To let signed-in users get a plain-language answer to their exact question, set `ANTHROPIC_API_KEY` on the API (model defaults to `claude-sonnet-5-5`; override with `TRADEBRIDGE_LLM_MODEL`). The model receives only the question and the retrieved public trade figures, is told not to add numbers, and is limited to 30 calls per organization per hour. Anonymous requests never reach the LLM, and any provider error falls back to the deterministic answer. Note that this sends the question text to Anthropic.

## Operating controls

- `TRADEBRIDGE_OWNER_APPROVAL_USD` (default 50000): orders and quote awards at or above this value must be made by the organization owner.
- `TRADEBRIDGE_SESSION_MAX_AGE_SEC` (default 43200): a login cannot be refreshed beyond this age.
- Verified companies can be suspended with `POST /v1/admin/kyb/{id}/revoke` (reason required). Companies in embargoed countries, and real organizations trading with fictional demo profiles, are blocked.
- Email links carry their token in the URL fragment so it never reaches servers or referrers.

## Payments

TradeBridge does not move money. For each order the buyer records a payment it sent (amount and bank/L-C reference) and the supplier confirms what actually arrived; only the supplier can mark an order paid. Every step is audited and notified. Cancelled orders are excluded from contract-value totals.
