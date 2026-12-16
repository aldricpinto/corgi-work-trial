# Track 1 · Commercial policy administration

A broker issues and changes commercial coverage. A policyholder pays through Stripe Checkout. Both see the same dated policy history, calculation snapshots and running balance. QuickBooks Online mirrors the posted transactions. All provider activity uses fictional data and sandbox accounts.

[Requirements and acceptance criteria](REQUIREMENTS.md) · [Decision log](DECISIONS.md) · [Sandbox evidence](evidence/README.md) · [Deployment and public QA](DEPLOYMENT.md) · [Demo script](SUBMISSION.md)

## Reviewer guide

**[Open the live sandbox demo](https://corgi-policy-admin-t4kh.onrender.com)** · [Health check](https://corgi-policy-admin-t4kh.onrender.com/healthz) · [Hosted verification](evidence/hosted/README.md)

Render Free can take about a minute to wake up. The database is shared. Please use fictional information and Stripe test cards only.

- Choose **Broker** to issue policies, add coverage, correct dates, cancel and check accounting. Choose **Switch role** → **Policyholder** to see Sunrise Coffee policies, pay the balance and inspect the statement. No password is required.
- **POL-001** is the untouched starting example. Use a separate policy for a recorded walkthrough.
- **DEBRIEF-001** on the hosted database was prepared with two confirmed Stripe payments totaling $4,254.93. Open **Broker → DEBRIEF-001 → Equipment → Correct date**. Preview June 24, 2026 to see **+$23.02**. Close the panel to keep the original state. Confirmation appends an adjustment. Use a separate policy for a full walkthrough. The prepared records are shared, so later changes will be visible to other reviewers.
- [Fresh database instructions](DEPLOYMENT.md#prepare-the-reviewer-policies) explain how to prepare that state without inventing any payments.

## Architecture and financial rules

One FastAPI service serves the built React + TypeScript interface and a same-origin JSON API. Synchronous SQLAlchemy 2 sessions use PostgreSQL and Alembic. Vite, Tailwind and shadcn/ui build the browser views. The browser requests previews from the same Python functions used at confirmation.

| Storage | Responsibility |
|---|---|
| customers, policies, coverages | Insured business, policy term, cancellation date and current coverage |
| policy_events | Append-only history with reasons, effective dates and recording times |
| ledger_entries | Immutable signed postings, original links and pricing snapshots. Only accounting sync metadata can change |
| payment_operations | Stripe attempts, status, retry relationships, references and idempotency keys |
| quickbooks_tokens | Encrypted server-side OAuth grants, independent of policy transactions |

USD amounts are integer cents. Count actual calendar days including the start and excluding the end. Multiply full-term cents by covered days and divide by original term days, rounding half up once per coverage. A correction posts the revised price less cumulative premium already billed. Cancellation is the first uncovered day. Earned premium uses that same day-count rule. Credit equals billed less earned.

**Balance** equals the sum of signed entries. Charges and settled refunds increase it. Premium credits and settled payments decrease it. Apply credits to debt before refunding excess cash, newest payment first. A failed refund leaves credit outstanding. A late failure after success appends a reversal. PostgreSQL owns the obligation, Stripe confirms cash and QuickBooks mirrors both. See the [worked correction](#live-debrief--paid-endorsement-and-date-correction) and [cancellation example](#cancellation-and-stripe-refunds).

## Verification and limits

- Local production build, 84 Pytest cases and migration checks passed. PostgreSQL tests use disposable schemas. Transport fixtures cover timeouts, rollback, stale previews, duplicates, OAuth callback validation, concurrent refresh and safe retries. A separate local two-start check exercised secure cookies, health and persistence under hosted settings.
- [Actual provider evidence](evidence/README.md) includes three-way reconciliation, a late Stripe failure, a retry after a lost QuickBooks response, token renewal and both browser roles. Hosted verification is recorded separately in the [deployment evidence](evidence/hosted/README.md).
- The MVP assumes one base coverage and one optional endorsement, full-balance payments, USD, no fees or taxes and no post-cancellation edits. The open demo roles allow visitors to change shared fictional records. This is unsuitable for real customer data.
- The **late Stripe refund reversal in QuickBooks** remains unverified. Stripe and the local ledger were tested for late failure. Before real use, verify the unapplied payment and later settlement in QuickBooks, add individual authentication, restrict access, automate reconciliation alerts and review account mappings.

## Local portal and API

Use Docker Compose, uv with Python 3.11, and Node.js with npm. For a fresh checkout, copy `.env.example` to `.env` in the repository root. Generate separate `POSTGRES_PASSWORD` and `SESSION_SECRET` values with `openssl rand -hex 32`. Leave `DATABASE_URL` empty for local development. Only sandbox payment workflows require Stripe credentials. Pytest uses local fixtures.

```sh
cd frontend
npm ci
npm run build
cd ../backend
docker compose --env-file ../.env -p corgi-trial up -d --wait db
uv sync --locked
uv run alembic upgrade head
uv run python seed.py
uv run pytest -q
uv run uvicorn app.main:app --no-access-log
```

Open the [local portal](http://127.0.0.1:8000/). Choose Broker, open Sunrise Coffee LLC, select Financial statement and click Policy issued to inspect its recorded price. Use Switch role to enter the policyholder portal. The policyholder session only shows Sunrise Coffee policies. Brokers can inspect QuickBooks synchronization in the financial statement.

For frontend development, leave FastAPI running and use `npm run dev` from `frontend/`. Vite proxies requests to the same API. The production build uses hash navigation and runs directly from FastAPI.

## API access

Open [the local API documentation](http://127.0.0.1:8000/docs). Use `POST /session` with `{"role":"broker"}` or `{"role":"policyholder"}`, then `GET /policies`. The role selector is intentionally open for fictional demo use. Policyholder access is limited to Sunrise Coffee LLC. POL-001 starts with a $3,650.00 charge and no payments.

For `POST /policies`, send a fresh UUID as the `Idempotency-Key` header per issuance. A repeat returns HTTP 409. Amounts are integer USD cents and the policy end date is exclusive.

Tests create and drop temporary schemas on the local Compose instance. The seed is repeatable. Stop PostgreSQL with `docker compose --env-file ../.env -p corgi-trial stop db` from `backend/`.

## Stripe sandbox payments

1. Set `STRIPE_SECRET_KEY` to a sandbox key starting with `sk_test_` in the ignored root `.env`. Set `APP_URL` to the exact browser origin, normally `http://127.0.0.1:8000`. Use that same host to preserve the session on return.
2. Install the [Stripe CLI](https://docs.stripe.com/stripe-cli) and use `stripe login` for the same sandbox. In a separate terminal run the following listener and keep it running.

```sh
stripe listen --events checkout.session.completed,checkout.session.expired,checkout.session.async_payment_succeeded,checkout.session.async_payment_failed,payment_intent.payment_failed,refund.created,refund.updated,refund.failed --forward-to http://127.0.0.1:8000/webhooks/stripe
```

3. Save the listener's signing secret as `STRIPE_WEBHOOK_SECRET` in the local `.env` and restart FastAPI. Keep secrets out of recordings. For a deployment use the registered HTTPS endpoint's own signing secret.
4. To keep POL-001 unpaid, issue a separate policy for the existing Sunrise customer as broker. Switch to policyholder, select that policy and choose **Pay now**. Choose Card in hosted Checkout. Use [Stripe test cards](https://docs.stripe.com/testing) with a future expiry and a test CVC. Use `4000 0000 0000 0002` for a decline, then `4242 4242 4242 4242` to succeed. Use the Checkout Back action to cancel before payment.
5. Open **Financial statement** to inspect payment attempts and the posted transaction. Click **Payment received** for the Stripe references. See the [captured sandbox evidence](evidence/stripe/README.md).

Only the policyholder can start or cancel checkout. The server charges the full ledger balance. `POST /policies/{id}/checkout` reuses an open session. `POST /policies/{id}/payments/{operation_id}/cancel` expires it at Stripe. Both authorized roles can read `GET /policies/{id}/payments`.

A browser return only refreshes status. Settlement requires a verified event at `POST /webhooks/stripe` and a server-side Stripe readback. If confirmation remains pending, check the listener, restore delivery and refresh the policy. A missed event needs redelivery. Do not manually insert a payment. Brokers can inspect QuickBooks synchronization in the financial statement.


## Live debrief · Paid endorsement and date correction

Use a **new policy for the existing Sunrise Coffee LLC customer** to leave POL-001 unchanged. Keep the Stripe listener running. The [recorded acceptance run](evidence/endorsements/README.md) used a disposable schema, so the QA policy is absent from the local demo.

1. As broker, issue General liability from January 1, 2026 to January 1, 2027 (exclusive) at $3,650.00. Note the new policy number.
2. Switch to policyholder, open that policy and pay the full balance through Stripe sandbox Checkout. Wait for confirmation.
3. As broker, open Overview → Add coverage. Enter Equipment coverage, July 1, 2026 and a full-term price of $1,200. Confirm the preview of 184 days and $604.93.
4. As policyholder, pay the $604.93. Verify the balance is zero.
5. As broker, select **Correct date** on Equipment coverage. Enter a reason. Try different dates without posting. June 24 gives 191 days and a revised $627.95. Confirm to append **+$23.02**. July 8 instead would credit $23.01 from the original July 1 price.
6. In Financial statement, inspect the original charge, the second payment and the date correction independently. Policy history links the reason and the previous and new dates to the posting. Both portals can inspect these records.

**Calculation to explain.** The three-week delay determines when the correction is recorded. The replacement effective date determines how many days are covered. Reprice all covered days, round once to cents, then subtract the cumulative premium already billed for that coverage. Rounding seven days separately gives $23.01 and leaves a one-cent shortfall. Repeated changes always start from the latest billed premium. Credits reduce debt first. Stripe automatically refunds the remaining credit. The credit stays visible until settlement.

### Change API

Both POST routes require the broker role. First add `?preview=true`, then submit the same financial inputs and the returned `preview_token` without that query parameter. A stale or duplicate confirmation returns HTTP 409. Review a fresh preview before trying again.

- `/policies/{id}/endorsements` accepts `coverage_name`, `effective_date` and `full_term_premium_cents`. The MVP supports one additional coverage. A new charge must round to at least one cent.
- `/coverages/{id}/corrections` accepts `effective_date` and requires a nonblank `reason` on confirmation. A valid date change with no cent difference still creates a historical record.

Previews do not call Stripe. A balance-changing confirmation closes an open unpaid Checkout. Submitted or unresolved payments block the change until resolved. The policyholder can start a fresh checkout for the new balance.

## Cancellation and Stripe refunds

Run the migration, rebuild the frontend and restart the listener above with all three refund events. See the [sandbox run and screenshots](evidence/refunds/README.md).

1. On a separate policy, follow the correction demo above. Either pay the $23.02 or leave it due.
2. As broker, select **Cancel policy**, enter October 1, 2026 as the first uncovered day and add a reason. Previewing has no financial effect. Confirmation ends all coverage on that date and locks further edits immediately.
3. The base earned $2,730.00 and equipment earned $325.48. Subtract $3,055.48 earned from $4,277.95 billed to credit $1,222.47. With the correction unpaid, $23.02 of the credit clears the debt and $1,199.45 returns to the customer. With no payments, earned premium stays due.
4. In either portal, open **Financial statement**. Inspect each cancellation credit, the refund history and the original payment references. **Policy history** retains the effective date and reason. Refresh after delayed Stripe notifications.

The broker previews with `POST /policies/{id}/cancellations?preview=true` using `effective_date`. Confirm without the query parameter, including the date, `reason` and `preview_token`. Both roles can view `GET /policies/{id}/refunds`.

**Recovery.** A pending refund reserves the amount and blocks coverage changes. Brokers use **Check refund status** to retrieve the provider result or repeat an uncertain request with its saved key. If the request has no Stripe ID after 24 hours, reconcile it in Stripe before any manual recovery. A failed attempt leaves the credit outstanding. **Retry refund** targets that attempt alone through `POST /payments/{operation_id}/retry-refund`, capped by remaining credit and the payment's refundable amount. A permanently rejected card requires manual resolution. The MVP has no alternate payout method or background worker.

## QuickBooks Online sandbox

[Actual reconciliation and retry evidence](evidence/quickbooks/README.md) includes both sandbox providers and the PostgreSQL statement.

1. Use one US USD sandbox and a development app with `com.intuit.quickbooks.accounting` access. Obtain an initial refresh token for that app and company using the [Intuit OAuth playground](https://developer.intuit.com/app/developer/playground). Keep `QBO_REALM_ID`, `QBO_CLIENT_ID`, `QBO_CLIENT_SECRET` and `QBO_REFRESH_TOKEN` in the ignored root `.env` or server secrets. The Phase 1 script's temporary `QBO_ACCESS_TOKEN` is unused by the application.
2. Run `uv sync --locked` and `uv run alembic upgrade head` in `backend`. Keep the high-entropy `SESSION_SECRET` stable. The server derives a purpose-specific encryption key from it. The encrypted database grant holds the latest rotating tokens. Use one database per grant and one company per database. If migrating to a fresh deployment, authorize a separate grant or transfer the encrypted grant with its key. Avoid competing refreshes from two databases.
3. Restart FastAPI. Create a new customer or issue a separate policy for the demo holder. Newly committed changes sync automatically. Existing demo records stay untouched until a broker requests synchronization or new activity occurs on that policy. Only the demo holder can use Checkout for their own policies.
4. As broker, open **Financial statement** to see the QuickBooks customer ID, transaction types, IDs and status. **Retry sync** or **Sync now** resumes the policy in posting order. A customer without a policy can be synced from **New policy**. Missing configuration leaves entries pending. For expired or revoked authorization, obtain a new grant for the same app and company, replace the initial refresh token, restart and retry. Never paste keys or tokens into the browser UI, logs or Git.

PostgreSQL commits first. Stripe verifies cash outcomes. QuickBooks mirrors the posted amounts using the sandbox's first active service, bank and accounts receivable accounts. Credits apply to the oldest open invoice within the policy. A cash refund uses an expense against receivables and a zero-dollar payment linking it to the credit. The credit memo is the only reduction to premium income.

The broker-only routes are `POST /ledger/{entry_id}/sync` and `POST /customers/{customer_id}/sync`. Accounting retries never invoke Stripe. Synchronization runs inline and can add provider latency. A crash or outage can leave pending or failed entries until the next posting or manual retry. No worker, scheduled backfill, provider-side edit import, fee accounting or production account mapping is included.
