# Public sandbox verification · December 15, 2026

[Live demo](https://corgi-policy-admin-t4kh.onrender.com) · [Health check](https://corgi-policy-admin-t4kh.onrender.com/healthz) · [Matched provider records](reconciled.json) · [Selected structured events](events.json)

The public Render Free service ran revision `0c44c7f` against Neon Free. The figures below were read back from the deployed API, Neon, Stripe test mode and the Intuit sandbox. Stripe IDs and log request IDs are shortened. The shared demo may change after this run.

| Policy | What was verified | Balance |
|---|---|---:|
| POL-001 | One untouched $3,650 issue charge, no payment or sync requested | $3,650 due |
| DEBRIEF-001 | Two hosted Checkout payments, $3,650 and $604.93. Invoices 176 and 178, payments 177 and 179. Both alternate dates previewed without saving | $0 |
| POL-6EF2F57A14EA | Three payments, corrected coverage, two cancellation credits and three successful refunds | $0 |
| POL-8618D5C421C3 | Automatic accounting after restart on a separate customer. Day-one cancellation cleared invoice 194 with credit memo 195 and payment 196 | $0 |

## Full workflow

The QA policy received $3,650 and $604.93 through Stripe Checkout. The July 8 preview gave a $23.01 credit. Moving July 1 to June 24 increased the premium by $23.02. The policyholder paid that adjustment. October 1 was the first uncovered day. The $920 base credit and $302.47 equipment credit returned $1,222.47 via refunds of $23.02, $604.93 and $594.52.

- PostgreSQL retained 11 independent entries and $3,055.48 net premium and net paid.
- Stripe confirmed $4,277.95 received and $1,222.47 refunded. Net retained was $3,055.48 before fees.
- QuickBooks invoices 180, 182 and 184 totaled $4,277.95. Credit memos 186 and 187 totaled $1,222.47. Receipts 181, 183 and 185 less purchases 188, 190 and 192 matched $3,055.48. Zero-dollar payment links 189, 191 and 193 cleared the credits. Invoice balances, remaining credits and the sandbox customer balance were zero.

## Recovery and persistence

Checkout ran before the Intuit consent step finished. The app recorded failed and pending sync states while cash settlement continued. The HTTPS callback stored the encrypted grant. Broker retries then processed four debrief entries and eleven QA entries. The later independent customer and cancellation confirmed automatic posting with authorization in place.

The public endpoint rejected an unsigned Stripe event with HTTP 400. Resending an authentic Checkout completion produced no duplicate posting. Invalid dates returned 422. The holder could see the same ledger without accounting controls and received 403 attempting a broker sync. Render stdout showed request IDs, routes, durations, statuses and business events.

Two Render restarts preserved the original ledger entry IDs, signed amounts and Stripe references. After the second restart, the stored grant still retrieved matching QuickBooks records. No money moved outside test mode. The late Stripe reversal in QuickBooks remains unverified.
