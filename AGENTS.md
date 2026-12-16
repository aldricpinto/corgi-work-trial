# Corgi work trial · Policy Administration

Build a polished, explainable demo in one development day within the 48-hour trial. The engineer presenting it must be able to defend each business rule and technical choice.

## Working agreement

- Implementation is approved. Ask for account setup, credentials via local configuration, or material business decisions when needed. Read [requirements](REQUIREMENTS.md) and [decisions](DECISIONS.md) first.
- Keep explanations short. Explain the business consequence of a tradeoff before adding complexity. Record material decisions, assumptions, gaps and changes with dates. Preserve superseded decisions.
- Use a modular monolith. Prefer one obvious path through each workflow. Avoid speculative abstractions, microservices, unrelated features and AI integrations.
- Work in small, demonstrable steps. First verify sandbox access, then test the financial rules, then deliver issuance, payment, coverage change, correction and cancellation in sequence. Check history and balances after each step. Save time for deployment, evidence and rehearsal.

## Approved implementation

- One Render service serves FastAPI and the built React, TypeScript, Vite, Tailwind and shadcn/ui frontend. Use Neon PostgreSQL, synchronous SQLAlchemy 2.0 sessions, separate Pydantic schemas and Alembic migrations.
- Keep backend routes, services and integrations under `backend/app/`. Put pure pricing functions in `services/calculations.py`, Pytest cases in `backend/tests/` and migrations in `backend/migrations/`. Organize `frontend/src/` into pages, components and lib. Reuse policy details across roles.
- Test each phase before proceeding. Follow this order.

1. Verify both sandbox connections and critical operations.
2. Test the pricing engine with Pytest.
3. Implement schema, issuance and ledger.
4. Build the React layout and both portals.
5. Integrate Stripe payments.
6. Add endorsements and corrections with live previews.
7. Implement cancellation and automatic refunds.
8. Complete QuickBooks synchronization.
9. Deploy, verify end to end and prepare submission materials.

## Financial safeguards

- Use fictional customers, USD and integer cents. Keep pricing in one deterministic backend implementation shared by previews and posting. Never calculate money with binary floats.
- Follow the approved date, half-up rounding and settlement rules in DECISIONS.md. Store immutable calculation snapshots for both portals.
- Preserve posted entries. Link adjustments to their originals. Record who acted, when, why, effective dates, pricing inputs, rounding and provider references where applicable.
- Commit related policy changes and statement entries together. Prevent duplicate financial effects on retries. Keep failed and pending attempts visible and separate from settled money.
- Test exact cents, date boundaries, repeated corrections, refunds and duplicate provider events. Run focused tests at each step and report what was actually verified.

## Demo and integration safety

- Use free sandboxes and test credentials only. Keep secrets and OAuth tokens server-side, out of Git, logs, screenshots and recordings. Never collect raw card details in the application.
- Enforce role and customer scope on the server. Keep demo access simple and document its limitations.
- Distinguish local simulations, pending requests, provider-confirmed sandbox results and failures in the UI and submission. Never silently substitute a mock for a failed integration.
