# Stripe sandbox refunds · December 15, 2026

Five isolated QA policies used a disposable PostgreSQL schema, the production frontend, FastAPI, Stripe-hosted Checkout and signed Stripe CLI notifications. Nine test payments were confirmed. The no-payment case never entered Checkout. The schema was removed after verification.

| Case | Policy | Refunds in posting order | Closing balance |
|---|---|---|---|
| Full payment | QA-17a7c214 | $23.02 + $604.93 + $594.52 = $1,222.47 | $0.00 |
| Correction unpaid | QA-217a1779 | $604.93 + $594.52 = $1,199.45 | $0.00 |
| Unpaid base only | QA-3e3b0d6a | $0.00 | $2,730.00 due |
| Equipment moved from July 1 to July 8 | QA-4cd8b3e2 | $23.01 | $0.00 |
| Two $10 payments, cancellation on day one | QA-c147e679 | One $10 refund failed after initial success. The other settled. | $10.00 credit |

The [Stripe API readback](readback.json) contains eight refund objects with matching test charges. References retain only the last eight characters. Compare with [portal statements](statements.json), where each entry lists type, signed USD cents and running balance in cents. Every Stripe status and amount matched. Both October 1 equipment cases reconciled to $3,055.48 net paid and earned.

The broker confirmed the fully paid cancellation in Chromium. Both roles inspected the cancellation calculation, refund reference, history and statement. Other cases used the same APIs for changes and Chromium for hosted payments. Replaying a signed refund.updated notification returned HTTP 200 with no extra posting.

- [Broker preview](full-preview.png)
- [Policyholder calculation](full-holder-detail.png)
- [Policyholder statement](full-holder-statement.png)
- [Policyholder history](full-holder-history.png)
- [Broker retry result](fail-result.png)

**Failure check.** Stripe's [refund failure test card](https://docs.stripe.com/testing) produced a late failure with reason `expired_or_canceled_card`. A linked reversal restored exactly $10. The broker retried that allocation. Stripe rejected the retry with HTTP 400 and created no new refund object. After fixing rejection handling, rechecking the same request key recorded failure. The other $10 stayed refunded. Successful recovery after a retry, delayed pending responses and transport timeouts were tested with local fixtures. No successful repayment of the failed $10 is claimed.
