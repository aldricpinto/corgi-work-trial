# Decision log · Policy Administration

## 2026-12-15 — Planning and approval

**Agreed constraints from the brief.** Prioritize financial accuracy and a working one-day demo. Use a modular monolith, integer USD cents, fictional data, test credentials and free sandboxes. Preserve financial history. The user approved implementation and the following trial assumptions.

### Approved pricing and corrections

- Use calendar dates. Include the start and exclude the end. A cancellation date is the first uncovered day. Count actual days in the original term, including leap days. Label the exclusive end in the UI.
- Treat each quoted price as the cost for the entire original term. Issue coverage independently of payment status. For each coverage, multiply its full-term cents by covered days, divide by original term days and round once to the nearest cent, half up. Keep the fraction exact until rounding.
- Reprice a corrected coverage from the replacement date to term end. Append the new rounded price minus its previously posted net premium, including prior corrections. Preserve the original, link the change and record the reason. A later date can produce a credit. Record a valid date change even if the difference rounds to zero.
- Separate the effective date from the time the broker records the change. Derive current coverage from the latest version and retain earlier versions for the timeline. See the [worked example](REQUIREMENTS.md#live-rehearsal-with-fictional-data).

### Approved settlement and cancellation

- Balance = charges + signed adjustments − confirmed payments + confirmed refunds. Positive means the customer owes money. Negative means the customer has credit. A premium credit changes the price. A refund returns cash.
- On cancellation, calculate earned premium separately for each coverage from its latest start to cancellation, with zero days if it has not begun. Allow cancellation from policy start up to but excluding term end. Post earned minus previously billed net premium per coverage. This avoids rounding earned and unused amounts independently.
- Apply credit against outstanding charges first without fees or penalties. Automatically refund any remaining credit to confirmed payments, newest first, capped by each payment's unrefunded amount. Use the same rule for a downward correction. Prevent overlapping settlement attempts and stale checkouts. Only confirmed payments and refunds affect balances. Failed, expired or pending attempts have no effect.

### Approved architecture

One repository and one deployed FastAPI service serving a built React/TypeScript UI and API, with managed PostgreSQL. Use Vite, Tailwind and shadcn/ui. Deploy the UI and API together on Render with Neon PostgreSQL. A single origin simplifies deployment and demo sessions. Hosting availability is unverified.

SQLAlchemy 2.0 with synchronous sessions, separate Pydantic schemas and Alembic replaces the proposed SQLModel stack. Keep database models independent from API contracts. Test with Pytest.

Six core tables store customers, policies, coverages, policy_events, ledger_entries and payment_operations. Current coverage lives on the coverage row. Events preserve old and new values. Lock the policy and post changes atomically. Sum immutable signed ledger amounts in posting order. Store calculation snapshots and original entry links so later edits cannot change historical explanations. Link each settled operation to at most one posting. Only provider sync metadata may change on existing entries.

Keep policy history, pricing, statement entries and provider adapters in the same application. PostgreSQL holds the authoritative policy and statement. Stripe confirms money movement. QuickBooks mirrors accounting records. Store provider IDs and operation status so retries can reconcile uncertain results. Use a visible manual retry for accounting failures. No separate worker or queue planned.

### Sandbox feasibility and open checks

**Documentation checked, accounts untested.** Both appear feasible at no cost for sandbox testing. No credentials, authenticated requests or provider evidence have been verified.

- **Stripe.** Use hosted Checkout with test cards, verify payment status server-side and deduplicate signed webhook events. Test a decline, a successful charge and a partial refund before relying on the flow. See [sandbox testing](https://docs.stripe.com/testing), [refunds](https://docs.stripe.com/refunds) and [sandbox pricing guidance](https://support.stripe.com/questions/understanding-stripe-sigma-and-data-pipeline-pricing).
- **QuickBooks Online.** Connect one US sandbox company via OAuth 2.0. Verify token refresh, customer and service item setup, then create an invoice, linked payment and separate adjustment. Use a supplemental invoice for an increase and a credit memo for a decrease. Verify how a cash refund clears the credit without reducing revenue twice. Until proven, disclose any missing accounting steps. See [free sandbox confirmation](https://help.developer.intuit.com/s/question/0D5TR00001bwogC0AQ/a-sandbox-company-appeared-in-my-products-billing-im-concerned-i-will-be-charged-for-this-and-it-is-connected-to-a-merchant-account-why-and-how-did-it-appear-can-i-remove-it-will-i-need-to-follow-up-with-someone-to-cancel-it-will-i-owe-anything), [sandbox setup](https://static.developer.intuit.com/output_html/qbo/docs/develop/sandboxes/manage-your-sandboxes.html) and [linked transactions](https://static.developer.intuit.com/output_html/qbo/docs/workflows/manage-linked-transactions.html).

## 2026-12-15 — Phase 1 started

Stripe and QuickBooks Online are selected. Both API hosts returned HTTP 401 without credentials. This verifies HTTPS reachability only. Use a temporary Intuit Playground token for initial sandbox checks. Verify OAuth refresh separately with development credentials before relying on ongoing sync. Authenticated operations and reconciliation remain unverified.

The [Phase 1 checker](backend/scripts/check_sandboxes.py) reads root `.env` or environment variables. Run `python3 backend/scripts/check_sandboxes.py` for read-only checks. With `--write trial01`, it submits a Stripe test decline, $5 payment and $2 partial refund, and independent QuickBooks sandbox records for a fictional $5 invoice, linked payment, $2 credit and refund expense. Reuse the same run ID for immediate retries and check provider records before repeating uncertain writes. The accounting check links the expense to the credit through accounts receivable, following [Intuit's transaction guidance](https://static.developer.intuit.com/output_html/qbo/docs/workflows/manage-linked-transactions.html). This is a proposed reconciliation check pending real sandbox results.

Five local input checks passed without network calls. These covered a live-key prefix, invalid company ID and three malformed run IDs. No sandbox writes or authenticated tests have run. Hosted Checkout, webhook delivery and the app's accounting sync require later integration tests.

## 2026-12-15 — Phase 1 sandbox transactions verified

Both authenticated API checks passed with test credentials. These were independent provider calls from the checker. Application integration is still ahead.

- Stripe run `trial03` returned the expected card decline, then confirmed a USD 5.00 payment (ID ending `07WfT499`) and USD 2.00 partial refund (ending `0S6HeB0L`). The original sandbox charge confirmed 200 cents refunded. Net received was USD 3.00 before fees. The first two runs stopped at HTTP 400. The account's API rejected explicit payment method types, so use dashboard-managed methods. Validate sandbox mode on the original charge because the refund response did not supply that flag. Reusing the same idempotency keys returned the same payment.
- QuickBooks US sandbox run `trial01` created customer 58, invoice 145 for USD 5.00, payment 146, credit memo 147 for USD 2.00, expense 148 against accounts receivable and zero-dollar linking payment 149. The invoice balance, remaining credit and customer balance all returned zero. Use this mapping for confirmed cash refunds.
- Keep a single credit memo per premium reduction. The linked expense settles the credit. The open customer balance is zero even though the business retains USD 3.00.
- Remaining checks include OAuth refresh with Intuit development credentials, hosted Checkout, signed webhook delivery and automated sync from the app. Do not rerun these write IDs as a substitute for reading saved records.

## 2026-12-15 — Phase 2 financial engine

- The [calculation engine](backend/app/services/calculations.py) uses only the Python standard library. Divide the integer price times covered days by term days. Add one cent when twice the remainder reaches the denominator. This implements half-up rounding without a rounded daily rate.
- Corrections and cancellations return immutable before and after calculations plus the signed difference. Require the coverage's cumulative billed premium to match its current price before adjusting. A mismatch needs reconciliation. Persisting snapshots and checking concurrent changes belong to the ledger workflow.
- Settlement takes net billed premium across coverages and confirmed payment amounts after confirmed refunds, ordered oldest first. It returns the signed balance and a newest-first refund plan. The caller must exclude unsettled money and guard against overlapping attempts.
- Python 3.11 and Pytest are configured in `backend/`. Run `uv run pytest -q` there. All 31 tests passed. A separate Decimal half-up cross-check matched all 365 sequential equipment corrections and 365 cancellation dates in 2026. The Sunrise Coffee correction adds $23.02. The Oct 1 credit is $1,222.47 and the refund falls to $1,199.45 if the correction is unpaid.

## 2026-12-15 — Phase 3 issuance and ledger

- Use PostgreSQL 17 in local Docker Compose on loopback port 55432. Alembic revision `c19471d8e3c9` creates the six domain tables. The local setup is documented in [README.md](README.md). No hosted database is required for development.
- A broker supplies a UUID `Idempotency-Key` for each issuance. Use it as the policy ID so simultaneous retries contend on the primary key. One succeeds and duplicates return HTTP 409. The caller owns the transaction. The service flushes the policy, coverage, issuance event and charge in order and locks the policy row before posting.
- Reuse the Phase 2 calculation and store its inputs, output and rounding rule in JSONB. PostgreSQL protects posted rows and policy events against edits, deletion and truncation. Only the two accounting sync fields on a posting may change. Enforce one premium per policy, one posting per event and coverage, and one matching posting per successful cash operation.
- Compute balances from signed entries and running totals in posting order. Use signed demo cookies and enforce the fixed Sunrise customer ID server-side. Anyone can select either role in this demo. It is unsuitable for real customer data.
- Verified 46 tests on the local setup, including rollback after charge insertion, concurrent retries, permissions, direct SQL protection and migration reversal in an isolated schema. Alembic found no drift. Both roles saw one unpaid POL-001 with 365 days and a $3,650.00 balance after two seed runs. Payment records in integration tests are local fixtures only. No provider transactions were generated in Phase 3.

## 2026-12-15 — Phase 4 broker and policyholder portals

- React, TypeScript and Vite share a policy detail view, statement, event history and shadcn/ui calculation sheet. Tailwind styles both portals. The single-policy holder opens directly on their policy. The broker can search policies and issue coverage for an existing or new customer.
- FastAPI serves the production build from the same origin. Hash navigation preserves the existing API paths and signed session cookie. Vite proxies API calls during development. Backend authorization remains authoritative.
- Parse USD input from digit strings to integer cents. Show inclusive coverage dates on the overview and the exclusive end in the calculation. The statement and sheet read posted balances, day counts, rounding and amounts directly from the API. No client-side repricing.
- Customer creation and issuance are separate requests. A saved customer remains selected if issuance fails. Reuse one issuance UUID per form for retries. Payments, changes, cancellations, refunds and accounting sync are labeled as later phases.
- Production build and all 46 backend tests passed. A temporary Playwright run in Chromium exercised desktop and mobile layouts against FastAPI and an isolated PostgreSQL schema. Verified retry after an intentionally interrupted list request, search, invalid amount correction, customer creation, issuance, history, calculation inspection, role switching, session reload and cross-customer denial. No provider calls or simulated settlements. The browser harness was temporary and is separate from the Pytest suite.

## 2026-12-15 — Phase 5 Stripe Checkout

- Charge the full outstanding ledger balance server-side. Under a policy lock, reserve one pending operation and persist its Stripe idempotency key before calling Checkout. Reuse the session on retries. Migration `52d1ab382f60` adds a partial unique index and decline history to the existing operations table.
- A card decline leaves hosted Checkout available for retry. Preserve each failed attempt by Stripe event ID. A terminal asynchronous failure, explicit cancellation or expiry ends that operation. Cancellation expires the session at Stripe. None of these outcomes decreases the balance.
- Verify the signature on the raw payload with the Stripe SDK. Retrieve the session and expanded PaymentIntent from Stripe and check sandbox mode, policy, operation, USD amount and settlement status. Post a single payment and mark the operation successful in one transaction. The policy lock and unique operation link protect against concurrent deliveries. The browser return only requests status.
- Local verification used the Stripe CLI and a disposable PostgreSQL schema. [Evidence](evidence/stripe/README.md) includes a real sandbox decline, $12.34 success, cancellation, separate expiry and signed webhook replay. Verified the persistent POL-001 still had only its $3,650.00 issue charge and zero attempts. No QuickBooks calls were made.
- Production build, 56 Pytest cases, migration drift check and browser regressions passed. Pytest uses stubbed Stripe responses and locally signed events. Sandbox results were captured separately. Delayed payment outcomes were exercised with fixtures. Local settlement depends on the CLI listener. Hosted webhook registration remains a deployment step.

## 2026-12-15 — Phase 6 endorsements and effective date corrections

- Reuse the Phase 2 engine in one preview and confirmation path. The signed difference is the revised rounded price less the cumulative coverage charges and adjustments. Payments are excluded from repricing. Both portals render the saved snapshot with the premium basis, day counts, before and after prices, net change and resulting balance.
- Use a read lock for the preview and an exclusive policy row lock for confirmation. Compare a fingerprint of the latest posting, pending Checkout, coverage and proposed financial calculation. This avoids a preview table and detects changes even when a later correction restores an earlier balance. A duplicate confirmation cannot post twice.
- Commit coverage, event and posting together. Each adjustment links to the first charge and retains the immediately previous price. The existing positive-charge constraint excludes a new endorsement that rounds to zero. Zero-cent date corrections remain traceable. No schema migration was needed.
- Previews never contact Stripe. Before changing the amount due, expire an open unpaid Checkout and block changes if settlement is in progress or the session is uncertain. Stripe expiry is external and cannot roll back with PostgreSQL. A subsequent database failure can require a fresh Checkout. Credits remain on account through Phase 6. Cash refunds are deferred to Phase 7.
- [Acceptance evidence](evidence/endorsements/README.md) shows both hosted sandbox payments and the $23.02 adjustment. Verified both portals, mobile views, stale preview recovery, concurrent submissions, rollback and pending Checkout expiry. Production build and all 63 Pytest cases passed. The persistent POL-001 still has one coverage, one $3,650 charge, one event and no payment attempts.

## 2026-12-15 — Phase 7 cancellation and refunds

- Confirmation locks the policy, checks the preview again, and commits the date, reason, calculation, per-coverage credits and pending refund allocations together. The first uncovered day can be in the future. Credits and refund requests happen on confirmation, edits close immediately and status switches on the effective date.
- Reuse the pricing and settlement functions. Subtract rounded earned premium from each coverage's cumulative billed price. Apply credit to debt first. Allocate any remainder across confirmed payments in reverse posting order, subtracting previous successful refunds. Use the same settlement path for negative corrections.
- Send each reserved request independently after commit. Verify sandbox charge, PaymentIntent, operation, policy, amount, currency and provider status. Only success posts cash. Signed refund notifications trigger a fresh Stripe read. Migration `b3c854101d17` keeps the six tables and links retries and unique reversal entries. A late failure restores credit without editing history.
- Unknown outcomes remain pending. The broker can retrieve a known refund or reuse the same key for less than 24 hours. After that, unresolved requests without IDs require manual reconciliation. A definitive failure permits one linked retry per attempt with a new key. Recheck available credit and reservations under lock. This keeps successful allocations intact.
- [Sandbox evidence](evidence/refunds/README.md) covers both October 1 totals, no payments, negative correction, split settlement, replay and late failure. The failing test card also rejected the retry. Successful retry was verified using a stubbed transport. The production build, 73 Pytest cases, Alembic drift check and both browser journeys passed. POL-001 retained one coverage, one event, one $3,650 issue charge and no payment attempts. QuickBooks remains deferred to Phase 8.

## 2026-12-15 — Phase 8 QuickBooks Online

- Keep the six business tables. Migration `ae21021cf801` adds one technical table for encrypted OAuth grants. Serialize refreshes with a PostgreSQL transaction lock, renew near expiry or once after HTTP 401, and commit rotated credentials independently of accounting results. A purpose-specific Fernet key derives from the server secret. Changing the secret requires a grant migration or fresh authorization and reset of the encrypted grant.
- Mirror committed ledger postings inline in a separate transaction, serialized per customer. Stop at the first failed dependency. Save prior successes and resume from the broker statement or a later posting. Stable [Intuit request IDs](https://static.developer.intuit.com/output_html/qbo/docs/learn/learn-basic-field-definitions.html) identify each customer, entry and credit application. No Stripe calls occur in the accounting service.
- Use exact decimal USD at the API boundary. Positive premium creates an invoice. Negative premium creates a credit memo. Zero-cent changes need no external posting. Rebuild open invoices and credits in ledger order for each policy. Apply credits oldest first. Stripe still returns cash newest payment first.
- Use the Phase 1 [linked transaction workflow](https://static.developer.intuit.com/output_html/qbo/docs/workflows/manage-linked-transactions.html) for refunds. A purchase against receivables and a zero-dollar payment clear the credit without reducing revenue again. A late refund reversal is a cash receipt and can leave an unapplied customer payment. This last edge case was not exercised against QuickBooks in this run.
- The [sandbox run](evidence/quickbooks/README.md) matched $3,055.48 retained with $0 due in PostgreSQL and QuickBooks. Stripe independently showed $4,277.95 collected and $1,222.47 returned. A forced response loss after invoice creation reused invoice 150 on retry. Verified actual OAuth refresh, encrypted grant reuse, both portals and a second unpaid negative correction. Production build, Alembic drift check and 80 tests passed. POL-001 retained its original unpaid charge and no external references.

## 2026-12-15 — Phase 9 release preparation

- Keep one free Render web service and a separate Neon PostgreSQL database. Build React from the npm lockfile and install frozen Python dependencies. Run Alembic and the repeatable seed at startup. Enable connection checks for sleeping databases and an HTTP health endpoint that queries PostgreSQL.
- Use signed HTTP-only session cookies with Secure on Render and SameSite=Lax for the hosted Checkout return. Generate request IDs server-side. Emit structured stdout logs using normalized routes and stack frames without exception messages, arguments, request bodies, headers or query strings. Disable Uvicorn access logging.
- Start hosted Intuit consent from the operator's machine with signed ten-minute state bound to the sandbox realm and registered HTTPS callback. Public roles cannot initiate consent. Store the rotating encrypted grant in the target database. Hosted callback exchange has fixture coverage only.
- The debrief seed creates only an unpaid policy. Two real sandbox payments and linked QuickBooks entries were [verified locally](evidence/debrief/README.md). Previewing alternate dates and restarting preserved the four postings. The original POL-001 retains one unpaid issue charge.
- The production build and 84 tests passed. Local startup checks used an isolated database and simulated hosted settings. Public deployment, hosted regression testing and recording are pending. Publication approval covers the repository and sanitized evidence only.

## 2026-12-15 — Public deployment and acceptance

- The later deployment approval supersedes the earlier publication-only scope. Created a dedicated Neon Free PostgreSQL 17 project and a free Render web service in Ohio. The Neon plugin provisioned the project and checked ledger state. Render's CLI validated the Blueprint and the official API created the service from GitHub with automatic deploys off. No paid compute, disk or worker was added.
- The first build could not locate uv. Install uv 0.11.17 explicitly and use python -m uv to sync frozen production dependencies. Revision `0c44c7f` went live at [the public origin](https://corgi-policy-admin-t4kh.onrender.com). Alembic reached `ae21021cf801` with no drift.
- Kept Checkout unavailable until Stripe issued the public test destination's signing secret. The Intuit development redirect received a real authorization and persisted the encrypted grant. The ledger continued through the initial accounting failure. The broker replayed pending postings after authorization. A fresh customer and policy verified automatic posting after restart.
- [Hosted evidence](evidence/hosted/README.md) records $3,055.48 retained and zero due across the QA policy, Stripe and QuickBooks. Confirmed two restarts, duplicate delivery handling, structured Render logs and both roles. Left POL-001 unpaid and DEBRIEF-001 paid through July 1 equipment coverage with no posted correction. Late refund reversal in QuickBooks is still unverified. No assignment submission.
