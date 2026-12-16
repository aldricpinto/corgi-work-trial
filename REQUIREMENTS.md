# Track 1 · Policy Administration · Work trial requirements

Source is the supplied Corgi work trial brief. The first two sections capture the brief. The remaining sections record approved project choices and acceptance tests.

## Required outcomes

A broker manages a commercial policy. The policyholder can see what is covered, pay what is owed and review the account. Both must be able to reconstruct how coverage changes affected the bill and how money moved.

1. Create a customer and issue a policy with coverage, start and end dates and premium.
2. Collect the premium through a sandbox and track payment status.
3. Add coverage mid-term, prorate the additional premium and collect it.
4. Cancel coverage and process the appropriate refund.
5. Show both roles a clear policy history and financial statement.
6. **Mandatory live debrief.** Three weeks after a paid coverage addition on a paid policy, the broker discovers coverage began one week earlier. Correct the date, preserve the original charge and show the revised amount due. Reviewers will vary the date and ask for the calculation.

## Evaluation and submission

| Criterion | Points |
| --- | ---: |
| Understanding the financial problem | 30 |
| Working application | 25 |
| Sandbox integrations | 20 |
| Live debrief | 15 |
| Engineering judgment | 10 |

- [ ] Deployed application URL accessible to reviewers.
- [ ] Demo credentials or instructions for both roles, including how to reach the paid correction scenario.
- [ ] Accessible GitHub repository identifying the selected track and dated decision log.
- [ ] Demo video of five minutes or less.
- [ ] Accessible, redacted evidence for both sandbox integrations. Match app amounts and reference IDs to provider records without requiring reviewer access to private dashboards.

## Approved MVP acceptance tests

Use the [approved financial rules](DECISIONS.md). Stripe and QuickBooks Online are the selected providers. Both environments must be free.

| Workflow | Observable pass condition |
| --- | --- |
| Issue | Broker creates a fictional business and policy. Reject invalid dates and nonpositive premiums. Show coverage, term and one initial charge. Unpaid status is visible. |
| Pay | Policyholder pays the outstanding balance. A confirmed payment reduces it once. A decline or abandoned checkout leaves it due. Replaying confirmation has no further effect. |
| Add coverage | Broker enters the coverage, effective date and full-term price. Preview shows days, rate basis and rounded charge. Posting adds one charge. Policyholder can pay it. |
| Correct | Broker supplies a reason and valid replacement date. Preview shows old and new dates, amounts, difference and resulting balance. Preserve prior charges and payments. Repeat from the latest version. Reject unchanged or out-of-term dates. |
| Cancel | Preview earned premium per coverage, credit and net refund or amount still due. End coverage on the selected date. A failed refund remains owed and retryable. Repeating cancellation cannot create another credit. |
| Review | Both roles see effective dates and action timestamps, coverage history, signed entries, running balance and payment/refund status. Policyholders cannot modify policies or access another customer's records. |
| Reconcile | Show Stripe payment and refund references and QuickBooks invoice and adjustment references. A failed accounting sync is visible and retryable without duplicating charges or payments. |

## Live rehearsal with fictional data

Use a policy covering Jan 1, 2026 through Dec 31, 2026. The exclusive end is Jan 1, 2027. The added coverage costs $1,200 for the full 365-day term.

| Event | Statement entry | Balance due |
| --- | ---: | ---: |
| Issue base policy | +$3,650.00 | $3,650.00 |
| Collect base premium | −$3,650.00 | $0.00 |
| Add coverage July 1 for 184 days | +$604.93 | $604.93 |
| Collect additional premium July 1 | −$604.93 | $0.00 |
| On July 22 correct July 1 to June 24 for 191 days | +$23.02 | $23.02 |

The corrected price is 120,000 × 191 ÷ 365 rounded to 62,795 cents. The original was 60,493 cents. The difference is **2,302 cents**. Pricing seven days separately gives 2,301 cents and leaves the total a cent short. The discovery date only timestamps the correction.

For a different date, count from that date to the exclusive end and repeat the calculation. Moving the date later can create a credit. Moving it back to the original date must reverse the cumulative difference exactly.

**Cancellation check.** After collecting the $23.02, cancel effective Oct 1. The base earned $2,730.00 for 273 days and the add-on earned $325.48 for 99 days. From $4,277.95 collected, refund $1,222.47. If the correction remains unpaid, refund $1,199.45 instead. Both cases end at zero after successful settlement.

## Approved boundaries

One business per policy, one base coverage and one optional add-on. Support repeated date corrections before cancellation. Use full-balance payments and simple demo role access. Exclude underwriting, claims, renewals, installments, taxes, fees, commissions, minimum premiums and post-cancellation edits. These are our trial assumptions.


## Approved product and API contract

- Offer two server-scoped demo sessions. The broker sees searchable policies, balances, refunds due and a create-policy form. Both roles share policy details, overview, statement and history. Only policyholders pay. Only brokers change coverage.
- Use a minimal Stripe/Linear-inspired layout with restrained color, right-aligned tabular amounts and side panels. Every charge or adjustment opens its original calculation, including dates, prices, day counts, rounding, previous amount, difference and reason where relevant. Show payment and refund references and status. Brokers can see and retry failed accounting syncs.
- Allow coverage before payment. Use actual days, inclusive starts, exclusive ends and half-up cent rounding. Apply credits to debt first and automatically refund the remainder without penalties. Show pending or failed attempts separately. The [decision log](DECISIONS.md) defines the exact rules.
- Provide live server previews before changes. Reject stale confirmations. A preview must never write a record or contact a payment provider.

| Method | Routes |
| --- | --- |
| GET, POST | `/customers`, `/policies` |
| GET | `/policies/{id}`, `/policies/{id}/statement`, `/policies/{id}/history` |
| POST with optional `?preview=true` | `/policies/{id}/endorsements`, `/coverages/{id}/corrections`, `/policies/{id}/cancellations` |
| POST | `/policies/{id}/checkout`, `/webhooks/stripe`, `/payments/{id}/retry-refund`, `/ledger/{id}/sync` |
| GET | `/integrations/quickbooks/callback` |
| POST | `/customers/{id}/sync`, `/policies/{id}/payments/{operation_id}/cancel` |
| GET | `/policies/{id}/payments`, `/policies/{id}/refunds`, `/healthz` |
| GET, POST, DELETE | `/session` |

The operator starts Intuit consent from a local script. Public demo roles cannot initiate or reconfigure the accounting connection.
