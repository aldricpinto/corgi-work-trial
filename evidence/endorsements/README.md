# Paid endorsement and correction · December 15, 2026

The acceptance run used a temporary PostgreSQL schema and fictional **QA-c85ca11c** under the Sunrise Coffee demo identity. Both payments went through Stripe-hosted sandbox Checkout and signed webhooks. The original POL-001 stayed unpaid. The timestamps show the actual test run. The policy dates reproduce the July debrief without backdating system records.

| Step | Verified result |
| --- | --- |
| Base policy | $3,650.00 charged and received. Stripe payment reference ends in 1XzpDuBF. |
| [Add equipment coverage](endorsement.png) | July 1 through December 31 covers 184 days. $1,200 × 184 ÷ 365 rounds to $604.93. |
| Collect the endorsement | Stripe received $604.93 on a second payment ending in 1ncutz4P. Balance was zero. |
| [Preview July 8](later.png) | A date variation on the same draft showed a $23.01 credit. This preview was discarded. |
| [Correct to June 24](correction.png) | 191 days repriced to $627.95. The original $604.93 stayed in place and the app posted a $23.02 charge. |
| [Inspect the broker statement](broker-ledger.png) | Five entries, $4,277.95 premium, $4,254.93 paid and $23.02 due. All four earlier rows and both payment records matched their pre-correction values. |
| [Review history](broker-history.png) | The correction records both dates, the broker's reason and a link to the financial entry. |

Both [broker](broker-breakdown.png) and [policyholder](holder-breakdown.png) could open the stored comparison, original charge and payment. See the [policyholder statement](holder-ledger.png) and [mobile comparison](holder-mobile.png).

[Selected Stripe and application results](sandbox.json) include the two payment readbacks, statement, stored calculation and a separate unpaid Checkout test. Screenshots include test transaction references. Credentials, card data and hosted URLs are excluded.

On the second QA policy, preview left Checkout open. Confirmation expired it at Stripe before posting. A competing edit then moved July 1 to July 8. The browser rejected an outdated June 24 submission and refreshed the comparison to $627.95 − $581.92 = $46.03. Both QA policies were discarded after verification.
