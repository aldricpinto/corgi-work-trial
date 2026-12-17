# Sandbox verification

The [hosted verification](hosted/README.md) uses Render and Neon. The earlier runs below used a local app with fictional customers, Stripe test mode and an Intuit development sandbox. No live funds moved. Transaction IDs are test references. The screenshots reflect the UI at each phase. Earlier screenshots may show features as upcoming.

| Evidence | What was checked |
|---|---|
| [Stripe Checkout](stripe/README.md) | Decline, successful retry, cancelled and expired sessions, signed event replay |
| [Endorsement and correction](endorsements/README.md) | Two confirmed payments, read-only previews and $23.02 adjustment visible in both portals |
| [Cancellation and refunds](refunds/README.md) | Paid, unpaid and negative corrections, split refunds and a late failure |
| [Multiple coverages](quickbooks/multiple-coverages.json) | Local 2027 policy, real sandbox payments and refunds. Equipment and Cyber liability paid together, Equipment corrected by $23.02. All three systems matched $3,115.48 retained and zero due. |
| [Three-way accounting](quickbooks/README.md) | Verified $3,055.48 retained and zero balance, including a deliberately lost response and duplicate prevention |
| [Debrief starting state](debrief/README.md) | Two confirmed test payments and four QuickBooks transactions, no correction posted |

## Initial provider checks · 2026-12-15

The [sandbox checker](../backend/scripts/check_sandboxes.py) called each provider independently before the app workflows were available. These references identify existing records. Avoid replaying the write runs to inspect them.

- Stripe run `trial03` confirmed a decline, a $5.00 payment ending in `07WfT499` and a $2.00 partial refund ending in `0S6HeB0L`. The sandbox rejected explicit payment method types, so the checker used dashboard settings. Reusing the payment key returned the same payment.
- QuickBooks run `trial01` created customer 58, $5.00 invoice 145, payment 146, $2.00 credit memo 147, expense 148 against receivables and zero-dollar linking payment 149. The invoice balance, unused credit and customer balance were zero. The business retained $3.00.

## Test boundaries

Provider evidence is separate from Pytest. The automated suite uses disposable local PostgreSQL schemas, stubbed provider transports and locally signed event fixtures. It covers rollback, stale previews, concurrency, delayed responses, OAuth token rotation, callback state checks, permission denial and log redaction.

Stripe actually reported a late refund failure in Phase 7. The ledger reversal was verified. The same card rejected the retry. Successful recovery after a failed refund and network timeouts were tested with fixtures. **The late refund reversal and its subsequent resolution in QuickBooks remain unverified.**

Only the hosted verification folder describes the public deployment.
