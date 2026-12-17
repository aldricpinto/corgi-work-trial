# Track 1 · Commercial policy administration

[Open the live application](https://corgi-policy-admin-t4kh.onrender.com) · [Health check](https://corgi-policy-admin-t4kh.onrender.com/healthz)

This commercial insurance demo follows a policy from issuance through payment, coverage changes and cancellation. Brokers and policyholders can trace each charge, credit and refund back to the policy history. All customers are fictional and both integrations use sandbox accounts.

## Try both roles

Choose a role on the welcome screen. No password is required. Use **Switch role** to change views.

- **Broker** — Create customers, issue policies, preview coverage changes, correct dates, cancel policies and retry failed accounting syncs.
- **Policyholder** — View Sunrise Coffee LLC policies, pay the outstanding balance through Stripe Checkout and review payment and refund status.
- **Both roles** — Open **Financial statement** and select a transaction to inspect its calculation or provider reference and the running balance.

Leave **POL-001** unpaid. For a full walkthrough, issue a separate Sunrise Coffee policy starting on a future January 1 in a non-leap year. New policies can start today or later in New York time. The end defaults to one year later and can be changed to any date after the start.

## Live debrief · Why $23.02 is due

**DEBRIEF-001** has two confirmed Stripe sandbox payments covering the $3,650 base premium and $604.93 equipment charge. Three weeks later, the broker discovers that equipment coverage began a week earlier.

Open **Broker → DEBRIEF-001 → Equipment → Correct date**. Preview June 24, 2026. The original term has 365 days and ends just before January 1, 2027.

| Equipment coverage | Calculation | Premium |
| --- | --- | ---: |
| July 1 start | $1,200 × 184 ÷ 365 | $604.93 |
| June 24 start | $1,200 × 191 ÷ 365 | $627.95 |
| Additional amount due | $627.95 − $604.93 | **$23.02** |

Each premium is rounded half up once to the nearest cent. Pricing seven days separately gives $23.01, one cent short. Confirming adds a separate adjustment and preserves both payments and the original charge. **Close without saving** to keep the example ready for the next reviewer.

## Stack and architecture

React, TypeScript, Vite, Tailwind CSS and shadcn/ui power both portals. FastAPI serves the production build and API on Render. SQLAlchemy 2.0 and Alembic manage PostgreSQL on Neon.

```text
Broker / Policyholder
         |
      FastAPI
         ├── PostgreSQL       Policies and financial ledger
         ├── Stripe           Payment and refund confirmation
         └── QuickBooks       Accounting records
```

## Local setup

Install Docker Compose, Python 3.11, uv and Node.js with npm. Copy `.env.example` to `.env`. Generate separate values for `POSTGRES_PASSWORD` and `SESSION_SECRET` with `openssl rand -hex 32`. Leave `DATABASE_URL` empty.

```sh
cd frontend
npm ci
npm run build
cd ../backend
docker compose --env-file ../.env -p corgi-trial up -d --wait db
uv sync --locked
uv run alembic upgrade head
uv run python seed.py --debrief
uv run pytest -q
uv run uvicorn app.main:app --no-access-log
```

Open the [local portal](http://127.0.0.1:8000/). Local seeds start unpaid. See [API, sandbox setup and recovery](OPERATIONS.md) and the [decision log](DECISIONS.md).

## Verification and limits

- All 91 backend tests and the production build passed locally. Automated tests use provider fixtures.
- The [hosted sandbox run](evidence/hosted/README.md) reconciled $3,055.48 retained and zero due across PostgreSQL, [Stripe](evidence/refunds/README.md) and [QuickBooks](evidence/quickbooks/README.md). See [all evidence](evidence/README.md).
- The shared demo can take a minute to wake. Use fictional data and test cards only.
- Each policy can have multiple coverages with distinct names. Payments cover the full USD balance. No taxes, fees or edits after cancellation.
- A late Stripe refund failure was verified in the ledger. Its reversal in QuickBooks remains unverified.
