# DEBRIEF-001 · Prepared December 15, 2026

The local persistent demo database contains a separate paid policy alongside the original unpaid POL-001. The [provider readback](verified.json) verified both Stripe PaymentIntents in test mode, QuickBooks invoices 172 and 174, and payments 173 and 175. The ledger retained four entries after restarting FastAPI.

- [Broker statement](debrief-statement.png) shows $3,650.00 and $604.93 collected, with no balance.
- [Policyholder statement](debrief-holder.png) shows the same financial history without accounting controls.
- [Correction preview](debrief-preview.png) shows June 24, 2026 and the $23.02 difference. A July 8 preview showed a $23.01 credit. Neither was submitted.

The database is excluded from Git. A newly seeded database starts unpaid. Follow [the preparation guide](../../OPERATIONS.md#prepare-the-reviewer-policies) to recreate the paid example.
