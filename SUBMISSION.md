# Track 1 · Policy Administration

## Reviewer links and access

| Item | Details |
|---|---|
| Public application | [Open the public demo](https://corgi-policy-admin-t4kh.onrender.com). Allow about a minute for a cold start. |
| Demo access | Choose **Broker** to manage policies or **Policyholder** to view Sunrise Coffee and pay. Use **Switch role** to change views. No credentials required. For the correction example, open DEBRIEF-001 and preview June 24, 2026. Close without saving to leave the starting state intact. |
| Source | [GitHub repository](https://github.com/aldricpinto/corgi-work-trial) · [Decisions](https://github.com/aldricpinto/corgi-work-trial/blob/main/DECISIONS.md) |
| Demo | Recording script below. Video URL pending recording. |
| Sandbox evidence | [Hosted run](https://github.com/aldricpinto/corgi-work-trial/tree/main/evidence/hosted) · [Stripe payments](https://github.com/aldricpinto/corgi-work-trial/tree/main/evidence/stripe) · [Endorsements](https://github.com/aldricpinto/corgi-work-trial/tree/main/evidence/endorsements) · [Refunds](https://github.com/aldricpinto/corgi-work-trial/tree/main/evidence/refunds) · [QuickBooks reconciliation](https://github.com/aldricpinto/corgi-work-trial/tree/main/evidence/quickbooks) · [Paid debrief policy](https://github.com/aldricpinto/corgi-work-trial/tree/main/evidence/debrief) |

The [public QA reconciliation](https://github.com/aldricpinto/corgi-work-trial/blob/main/evidence/hosted/reconciled.json) shows the complete settled example on POL-6EF2F57A14EA. The live debrief policy remains separate.

## Demo recording script · 4 minutes 35 seconds

Record a separate policy for the existing Sunrise Coffee customer. Keep POL-001 and DEBRIEF-001 intact. Use fictional details and sandbox cards only. Trim network waits and card entry. Hide dashboard credentials, hosted Checkout URLs and cookies.

### 0:00–0:35 · Issue

*Choose Broker, then New policy. Select the existing Sunrise customer and issue General liability.*

“This is a commercial policy for Sunrise Coffee. The broker can create a customer here or use an existing one. Coverage starts January 1, 2026 and ends just before January 1, 2027. The $3,650 annual price gives us a clean $10 per day. The first statement entry shows exactly what the customer owes.”

### 0:35–1:10 · Collect

*Switch to Policyholder. Open the new policy, pay in hosted Checkout and show the confirmed statement.*

“Stripe collects the payment. The server verifies the signed event and looks up the result before posting cash. The charge and payment stay on separate lines. The running balance is now zero.”

### 1:10–1:50 · Add equipment

*Switch to Broker. Add Equipment, $1,200 full term, July 1. Show the preview, confirm and pay as Policyholder.*

“Equipment starts halfway through the year. There are 184 covered days left. We multiply $1,200 by 184 over 365 and round once to $604.93. Now both charges have been paid.”

### 1:50–3:05 · Correct the effective date

*As Broker, open Correct date for Equipment. Try July 8, then June 24. Add a reason, confirm and open the new line.*

“Three weeks later, we discover that coverage actually began June 24. I can try any valid date here without changing the policy. Moving the date later would create a credit. Moving it a week earlier gives us 191 days and a revised premium of $627.95.

“The difference between $627.95 and the $604.93 already billed is $23.02. Pricing the seven days separately would give $23.01, a cent short. We reprice the entire period and subtract the cumulative posted premium. That also keeps repeated corrections accurate.

“Here are the original charge, its payment and the correction. The history records why we changed it.”

### 3:05–4:00 · Settle and cancel

*Pay $23.02 as Policyholder. Switch back, cancel effective October 1 and show the calculation and refund records.*

“October 1 is the first uncovered day. General liability earned $2,730 and equipment earned $325.48. We collected $4,277.95. That leaves $1,222.47 to return, newest payment first. If the correction were still unpaid, $23.02 of that credit would clear the bill and the cash refund would be $1,199.45.”

### 4:00–4:35 · Reconcile

*Open the broker statement and the matching QuickBooks sandbox records for this run.*

“PostgreSQL records the policy obligations. Stripe confirms the money that moved. QuickBooks mirrors the accounting. A credit memo reduces premium once. The refund clears the credit through receivables. A sync failure can be retried without charging or refunding the customer again. All three agree on $3,055.48 retained, and the customer owes zero.”
