# API and sandbox operations

[Local setup](README.md#local-setup) · [Hosting](#hosting) · [Prepare the reviewer policies](#prepare-the-reviewer-policies)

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

**Balance** equals the sum of signed entries. Charges and settled refunds increase it. Premium credits and settled payments decrease it. Apply credits to debt before refunding excess cash, newest payment first. A failed refund leaves credit outstanding. A late failure after success appends a reversal. PostgreSQL owns the obligation, Stripe confirms cash and QuickBooks mirrors both. See the [worked correction](#walkthrough) and [cancellation example](#cancellation-and-stripe-refunds).

For frontend development, leave FastAPI running and use `npm run dev` from `frontend/`. Vite proxies requests to the same API. The production build uses hash navigation and runs directly from FastAPI.

## API access

Open [the local API documentation](http://127.0.0.1:8000/docs). Use `POST /session` with `{"role":"broker"}` or `{"role":"policyholder"}`, then `GET /policies`. The role selector is intentionally open for fictional demo use. Policyholder access is limited to Sunrise Coffee LLC. POL-001 starts with a $3,650.00 charge and no payments.

For `POST /policies`, send a fresh UUID as the `Idempotency-Key` header per issuance. A repeat returns HTTP 409. Start on or after today in New York and end strictly after the start. Amounts are integer USD cents and the policy end date is exclusive.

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


## Walkthrough

For a read-only rehearsal, open DEBRIEF-001 and preview June 24, 2026 without saving. Its historic dates come from the seed. For the [full exercise](evidence/endorsements/README.md), keep the Stripe listener running and leave both prepared policies untouched.

1. Issue a separate General liability policy for Sunrise Coffee LLC at $3,650. Choose a future January 1 in a non-leap year and keep the default one-year term. Use the same year for every date below. For other terms the end is editable, with February 29 defaulting to February 28 the following year.
2. Switch to policyholder, open that policy and pay the full balance through Stripe sandbox Checkout. Wait for confirmation.
3. As broker, open Overview → Add coverage. Enter Equipment coverage, July 1 and a full-term price of $1,200. Confirm the preview of 184 days and $604.93.
4. As policyholder, pay the $604.93. Verify the balance is zero.
5. As broker, select **Correct date** on Equipment coverage. Enter a reason. Try different dates without posting. June 24 gives 191 days and a revised $627.95. Confirm to append **+$23.02**. July 8 instead would credit $23.01 from the original July 1 price.
6. In Financial statement, inspect the original charge, the second payment and the date correction independently. Policy history links the reason and the previous and new dates to the posting. Both portals can inspect these records.

**Calculation to explain.** The three-week delay determines when the correction is recorded. The replacement effective date determines how many days are covered. Reprice all covered days, round once to cents, then subtract the cumulative premium already billed for that coverage. Rounding seven days separately gives $23.01 and leaves a one-cent shortfall. Repeated changes always start from the latest billed premium. Credits reduce debt first. Stripe automatically refunds the remaining credit. The credit stays visible until settlement.

### Change API

Both POST routes require the broker role. First add `?preview=true`, then submit the same financial inputs and the returned `preview_token` without that query parameter. A stale or duplicate confirmation returns HTTP 409. Review a fresh preview before trying again.

- `/policies/{id}/endorsements` accepts `coverage_name`, `effective_date` and `full_term_premium_cents`. Coverage names must be unique within a policy, ignoring case and surrounding whitespace. A new charge must round to at least one cent.
- `/coverages/{id}/corrections` accepts `effective_date` and requires a nonblank `reason` on confirmation. A valid date change with no cent difference still creates a historical record.

Previews do not call Stripe. A balance-changing confirmation closes an open unpaid Checkout. Submitted or unresolved payments block the change until resolved. The policyholder can start a fresh checkout for the new balance.

## Cancellation and Stripe refunds

Run the migration, rebuild the frontend and restart the listener above with all three refund events. See the [sandbox run and screenshots](evidence/refunds/README.md).

1. On a separate policy, follow the correction demo above. Either pay the $23.02 or leave it due.
2. As broker, select **Cancel policy**, enter October 1 as the first uncovered day and add a reason. Previewing has no financial effect. Confirmation ends all coverage on that date and locks further edits immediately.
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

## Hosting

**[Public application](https://corgi-policy-admin-t4kh.onrender.com) · [Database health](https://corgi-policy-admin-t4kh.onrender.com/healthz) · [Hosted verification](evidence/hosted/README.md)**

Deployed December 15, 2026 (New York). The free Render Python web service in Ohio initially ran revision `0c44c7f` from GitHub with automatic deploys off. Neon Free hosts PostgreSQL 17 in AWS Ohio. The live service was created through the Render API using the commands in [render.yaml](render.yaml). It is managed directly. Do not apply a duplicate Blueprint to the live service.

- Stripe test destination — `https://corgi-policy-admin-t4kh.onrender.com/webhooks/stripe`
- Intuit development redirect — `https://corgi-policy-admin-t4kh.onrender.com/integrations/quickbooks/callback`
- Render Dashboard → corgi-policy-admin → Logs. Filter on the response’s X-Request-ID or event name. Avoid copying unfiltered provider logs.
- Manual deployments rerun Alembic and the repeatable seeds. Restart preserves all financial records. The original release used the free standard build and no paid disk or worker.

The steps below are for reproducing this environment from scratch.

### Free hosting

[GitHub Free](https://github.com/pricing) supports the public repository. Use a [Neon Free](https://neon.com/pricing) PostgreSQL project and a single [Render Free web service](https://render.com/docs/free). These plans support a small demo within their quotas. Choose the free plans explicitly. Stop if a paid plan or upgrade is required. Render sleeps after 15 idle minutes. Open the app before the review and allow time for the app and database to wake. A sleeping app may delay webhook delivery. Check Stripe delivery status and resend missed events after it wakes.

### Operator setup

1. Create a separate empty Neon Free database near the Render region. Copy its **direct PostgreSQL connection string** with TLS enabled into Render's secret environment settings as `DATABASE_URL`. Use the complete connection string from Neon. Never put it in Git, frontend variables or a recording.
2. Connect GitHub to Render and select **New → Blueprint** for this repository on `main`. Review [render.yaml](render.yaml). Keep the repository root as the build context. One Python service builds the frontend and installs the locked backend. Start runs migrations and the repeatable seeds before binding Uvicorn to Render's port. No persistent disk or paid pre-deploy command is needed. Automatic deploys are off.
3. Enter the server variables below. The webhook secret depends on the final URL. For a fresh service, omit the signing secret until the public destination exists. Use direct creation if the Blueprint cannot leave this value unset. Checkout and webhook verification fail closed. Do not run Checkout until it has been replaced. Save the exact assigned HTTPS origin as the demo URL.
4. Confirm `GET /healthz` responds with HTTP 200 and `{"status":"ok"}`. A failed migration prevents startup. Use the service logs to investigate. Never reset a populated database as a deployment fix.

| Variable | Render configuration |
|---|---|
| DATABASE_URL | Neon direct URI with TLS, one dedicated demo database |
| SESSION_SECRET | Generated by the Blueprint. Keep stable across deployments. Also protects OAuth grants |
| STRIPE_SECRET_KEY | Test secret beginning with `sk_test_` from the intended sandbox |
| STRIPE_WEBHOOK_SECRET | Signing secret of the public destination below. The CLI signing secret works only locally |
| QBO_REALM_ID, QBO_CLIENT_ID, QBO_CLIENT_SECRET | One US sandbox company and its Intuit development app |
| QBO_REDIRECT_URI | Add after Render assigns the HTTPS origin. Use the exact callback below |
| APP_URL | Leave unset to use Render's HTTPS external URL. For a custom domain use its exact HTTPS origin |
| QBO_REFRESH_TOKEN | Leave unset on Render when using the callback. Use a separate grant from local development |

Render supplies `RENDER`, `RENDER_EXTERNAL_URL` and `PORT`. No local Compose password, temporary Intuit access token or frontend secret is needed. The session cookie is HTTP-only, Secure on Render, SameSite=Lax and valid for eight hours. The [example environment](.env.example) is for local use. Do not upload it wholesale.

#### Stripe sandbox

Register the public [Stripe event destination](https://docs.stripe.com/webhooks) at `https://YOUR-HOST/webhooks/stripe` in the same sandbox as the secret key. Select only these eight events.

- `checkout.session.completed`, `checkout.session.expired`
- `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`
- `payment_intent.payment_failed`
- `refund.created`, `refund.updated`, `refund.failed`

Copy that destination's signing secret to Render. Save and restart. A missing or invalid signature must return 400 once configured. The backend verifies the raw request and reads back the provider result before posting cash. Stripe's browser redirect alone never settles the ledger.

#### QuickBooks Online sandbox

Use a development app and sandbox grant dedicated to this deployment. Keep the local integration separate so two databases never compete for a rotating refresh token. Use the accounting scope only. Keep the same sandbox company attached to this database.

1. Register `https://YOUR-HOST/integrations/quickbooks/callback` as the **Development** redirect URI in [Intuit](https://static.developer.intuit.com/output_html/qbo/docs/develop/authentication-and-authorization/faq.html). Set the identical `QBO_REDIRECT_URI` on Render. Restart after saving.
2. On the operator's computer use the matching development app ID, secret, realm and redirect URI in a private environment. Avoid overwriting another environment's local grant. From `backend`, run `uv run python -m scripts.connect_sandbox`. This opens Intuit in the default browser. Consent to the correct sandbox within ten minutes.
3. Check Render for `quickbooks.connect_succeeded`. The handler verifies signed state and company, exchanges the authorization code server-side, encrypts the grant in PostgreSQL and redirects to the portal. Never share the consent or callback URL containing query parameters. Retry authorization if access is revoked. A deployment without a grant cannot sync.
4. If the company has no active service, bank or accounts receivable account, configure the sandbox before posting. The MVP selects the first active match for each.

## Prepare the reviewer policies

The startup seed creates **POL-001** and **DEBRIEF-001** once, unpaid. Their existence alone does not prove payment. Never import local payment IDs or insert a cash row. Leave POL-001 alone.

1. As Policyholder open **DEBRIEF-001** and use hosted Checkout to pay $3,650 with a [Stripe test card](https://docs.stripe.com/testing). Wait for success.
2. As Broker add Equipment effective July 1, 2026 with a $1,200 full-term price. Verify 184 days and $604.93 before confirming.
3. As Policyholder pay $604.93. As Broker verify four entries, two successful payments, zero due and QuickBooks invoice and payment references. Preview June 24 and close without saving. The policy should retain July 1.
4. Use another fresh policy for all destructive QA or video recording. Confirmed corrections and cancellations change shared records. Recheck the debrief state before inviting reviewers.

### Release checks

Check /healthz, both roles and signed Stripe delivery. Use the walkthrough on a separate policy. Compare the final $3,055.48 retained and zero due with the [original hosted run](evidence/hosted/README.md). Check ledger references and OAuth persistence after restart. Filter structured logs by X-Request-ID and check that secrets and request contents are absent.
