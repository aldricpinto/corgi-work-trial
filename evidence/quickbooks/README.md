# QuickBooks Online and Stripe · December 15, 2026

**Actual sandbox run.** Juniper Coffee QA, policy POL-5CD5C9E9BF29, QuickBooks customer 59. A disposable PostgreSQL schema used a separate demo holder. The accounting client used the same encrypted local grant as the portal. The schema was removed after readback. POL-001 was excluded.

| Event | USD | QuickBooks Online reference |
|---|---:|---|
| General liability | 3,650.00 | Invoice 150, Payment 151 |
| Equipment from July 1 | 604.93 | Invoice 152, Payment 153 |
| June 24 correction | 23.02 | Invoice 154, Payment 155 |
| October 1 cancellation | −920.00 | CreditMemo 156 |
| Equipment credit | −302.47 | CreditMemo 157 |
| Refund of correction payment | 23.02 | Purchase 158, Payment 159 |
| Refund of equipment payment | 604.93 | Purchase 160, Payment 161 |
| Partial refund of base payment | 594.52 | Purchase 162, Payment 163 |

[Matched records in integer cents](reconciliation.json) contain Stripe PaymentIntent and refund IDs, ledger sequence, QuickBooks IDs and linked amounts. Customer-scoped readback found exactly three invoices, two credit memos, three purchases and six payments. Three payments were zero-dollar credit applications. Payment 163 linked expense 162 to $292.05 of memo 156 and $302.47 of memo 157.

- PostgreSQL net premium and net paid both equaled **$3,055.48**, balance **$0.00**.
- Stripe hosted Checkout collected $4,277.95. Three verified successful refunds totaled $1,222.47. Retained cash was **$3,055.48** before fees.
- QuickBooks invoice totals less credit memos and receipts less purchases both equaled **$3,055.48**. All invoices and credits were closed. Customer balance was **$0.00**.

**Recovery check.** The initial Phase 1 bearer token returned 401. The new development credentials obtained fresh tokens from Intuit and a second client reused the encrypted grant. The QA harness deliberately discarded the first successful invoice response after recording ID 150. PostgreSQL issuance committed. A broker retry received the same invoice ID from Intuit. Replaying a signed Stripe refund update returned HTTP 200. Subsequent provider queries found no duplicates.

[Failed sync](full-failed.png) · [Successful broker retry](full-retry-synced.png) · [Reconciled broker statement](full-cancel-synced.png) · [Policyholder calculation](full-holder.png)

**Second sandbox check.** [Customer 60](negative.json) had no payments. Moving equipment from July 1 to July 8 created credit memo 166 for $23.01. Payment 167 applied it against an invoice. The balance fell to $4,231.92. Cancelling on day one then cleared both invoices without a cash refund.

**Automated fixtures.** Pytest uses disposable schemas and stubbed provider responses. Concurrent 401 recovery, token rotation, lost expense responses, dependency failure and amount mismatch checks are fixture results. The browser and provider checks above were separate runs.
