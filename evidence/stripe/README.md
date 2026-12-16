# Stripe sandbox evidence · December 15, 2026

The browser ran the production React build against FastAPI and a disposable PostgreSQL schema. The fictional policy **QA-ea860ca0** used the demo policyholder identity. POL-001 was left unpaid. No real money moved.

| Check | Captured result |
| --- | --- |
| [Hosted Checkout](checkout.png) | The backend priced the policy at $12.34. Repeating the checkout request returned the same hosted session. |
| [Return without paying](cancel.png) | Stripe's Back action returned to the portal. The app expired session ending NXwEYv2j. The customer still owed $12.34. |
| [Card decline](decline.png) | Stripe recorded a failed charge ending 0TA9nonk. The payment history retained the decline and the open checkout could be resumed. |
| [Payment and running balance](payment.png) | A successful retry on the same session created a single −$12.34 payment, leaving $0.00. The payment reference ends in 0214Hfas. |
| [Stripe API readback and ledger after replay](sandbox.json) | The API returned a completed paid session with one declined and one successful charge. The second delivery of the same signed completion event returned HTTP 200. The ledger still contained exactly two entries including issuance. |

The Stripe CLI forwarded sandbox events to the local webhook. The QA harness replayed the original completion body and signature within the signature tolerance window. The JSON contains selected fields from Stripe, application statuses and signed ledger amounts. IDs are shortened in JSON. Screenshots include fictional data and a test PaymentIntent reference. No checkout URLs, signatures, credentials or card details are needed to review the results.

A separate QA policy verified expiry. Expiring its unpaid session through Stripe's API delivered an expiry event. The app marked it expired and retained the full balance. The temporary test schemas were removed after verification.
