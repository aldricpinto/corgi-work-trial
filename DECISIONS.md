# Decision log · Policy Administration

## 2026-12-15

### Architecture

I kept the React and TypeScript portals in one FastAPI service to simplify deployment and share calculation views. I chose synchronous SQLAlchemy 2.0 with separate Pydantic schemas to keep PostgreSQL models independent of the API. I used Codex for planning, implementation, testing and documentation.

### Demo access

I chose a role selector so reviewers can try both sides without passwords. The server limits policyholders to Sunrise Coffee, but anyone can select Broker and change shared fictional data.

### Premium calculations

I allowed coverage to start before payment and treated each quote as the price for the original term. I count actual days, including leap days and the start date, excluding the end date. I prorate in integer cents and round half up once per coverage to avoid daily rounding errors.

### Financial history

I record each policy change and its ledger entries together so they cannot diverge. I preserve original calculations and derive balances from signed entries so either role can reconstruct the bill.

### Corrections

I reprice from the corrected date and subtract the cumulative premium billed for that coverage to prevent rounding drift. I keep the original charge, link each adjustment and record the reason even when the price stays the same.

### Cancellation

I made cancellation the first uncovered day and credit billed premium less rounded earned premium per coverage. I apply credits to debt first and refund any excess without penalties, newest payment first. Confirmation locks edits and starts settlement immediately, even for future cancellations.

### Stripe

I use hosted Checkout to keep card details outside the app. I verify signed notifications against Stripe and use idempotency keys and unique ledger links to prevent duplicate payments and refunds.

### QuickBooks

I sync after the ledger commits so accounting failures cannot undo policy changes. Inline sync adds latency but avoids a worker, and retries never call Stripe. A late Stripe refund reversal remains unverified in QuickBooks.

### Hosting and logging

I chose Render Free and Neon Free to keep costs down and preserve records across restarts. I use request IDs and structured logs to trace failures without logging credentials or request contents.

## 2026-12-16

### Policy effective dates

I restricted new policies to current or future start dates to prevent accidental backdating. The existing policies starting January 1, 2026, were intentionally created using historical dates to test and demonstrate the retroactive correction scenario. Retroactive coverage corrections remain supported.

### Multiple coverages

I removed the initial one-endorsement limit because each coverage already has independent pricing and financial records. I reject duplicate names within a policy, ignoring case and surrounding whitespace, so brokers can tell which coverage they’re correcting.
