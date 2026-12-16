from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.observability import event as record
from app.auth import SUNRISE_ID
from app.integrations import stripe
from app.models import LedgerEntry, PaymentOperation, Policy

SESSION_EVENTS = {
    "checkout.session.completed", "checkout.session.expired",
    "checkout.session.async_payment_succeeded", "checkout.session.async_payment_failed",
}


def lock_policy(db: Session, policy_id: UUID) -> Policy:
    policy = db.scalar(select(Policy).where(Policy.id == policy_id).with_for_update())
    if not policy or policy.customer_id != SUNRISE_ID:
        raise HTTPException(404, "Policy not found")
    return policy


def outstanding(db: Session, policy_id: UUID) -> int:
    total = db.scalar(select(func.sum(LedgerEntry.amount_cents)).where(LedgerEntry.policy_id == policy_id))
    return int(total or 0)


def checkout(db: Session, policy_id: UUID) -> str:
    # Reserve a durable Stripe idempotency key before making a network call.
    with db.begin():
        lock_policy(db, policy_id)
        due = outstanding(db, policy_id)
        if due <= 0:
            raise HTTPException(409, "There is no outstanding balance.")
        if not 50 <= due <= 99_999_999:
            raise HTTPException(422, "This balance is outside Stripe's USD Checkout limits.")
        stripe.signing_secret()
        stripe.test_key()
        op = db.scalar(select(PaymentOperation).filter_by(
            policy_id=policy_id, operation_type="payment", status="pending"))
        if op is None:
            op = PaymentOperation(policy_id=policy_id, operation_type="payment", amount_cents=due,
                                  status="pending", idempotency_key=str(uuid4()))
            db.add(op)
            db.flush()
        op_id = op.id

    with db.begin():
        policy = lock_policy(db, policy_id)
        op = db.get(PaymentOperation, op_id)
        if op.status != "pending" or op.amount_cents != due or outstanding(db, policy_id) != due:
            raise HTTPException(409, "Payment changed. Refresh the policy first.")
        if op.stripe_checkout_session_id:
            session = stripe.retrieve_session(op.stripe_checkout_session_id)
        else:
            session = stripe.create_session(op, policy.policy_number)
            op.stripe_checkout_session_id = session["id"]
        validate_session(op, session)
        if session["status"] == "expired":
            op.status = "expired"
        elif session["status"] == "open" and session.get("url"):
            return session["url"]
    if session["status"] == "expired":
        raise HTTPException(409, "Checkout expired. Please start a new payment.")
    raise HTTPException(409, "Payment submitted. Waiting for Stripe confirmation.")


def validate_session(op: PaymentOperation, session: dict):
    if (session["livemode"] is not False or session["mode"] != "payment"
            or session["id"] != op.stripe_checkout_session_id
            or session["amount_total"] != op.amount_cents or session["currency"] != "usd"
            or session["metadata"].get("operation_id") != str(op.id)
            or session["metadata"].get("policy_id") != str(op.policy_id)):
        raise HTTPException(409, "Checkout does not match the payment record.")


def cancel(db: Session, policy_id: UUID, operation_id: UUID) -> str:
    with db.begin():
        lock_policy(db, policy_id)
        op = db.scalar(select(PaymentOperation).filter_by(
            id=operation_id, policy_id=policy_id, operation_type="payment"))
        if not op:
            raise HTTPException(404, "Payment not found")
        if op.status == "pending":
            expire_checkout(op)
        return op.status


def expire_checkout(op: PaymentOperation) -> None:
    """Caller holds the policy lock. Never release a submitted payment."""
    if not op.stripe_checkout_session_id:
        raise HTTPException(409, "Retry checkout to resolve the pending request.")
    session = stripe.retrieve_session(op.stripe_checkout_session_id)
    validate_session(op, session)
    if session["status"] == "open":
        session = stripe.expire_session(session["id"])
        validate_session(op, session)
    if session["status"] == "expired" and session["payment_status"] == "unpaid":
        op.status = "cancelled"


def process_event(db: Session, event: dict):
    kind = event["type"]
    if event["livemode"] or kind not in SESSION_EVENTS | {"payment_intent.payment_failed"}:
        return
    obj = event["data"]["object"]
    try:
        op_id = UUID((obj.get("metadata") or {}).get("operation_id", ""))
    except ValueError:
        return

    with db.begin():
        policy_id = db.scalar(select(PaymentOperation.policy_id).filter_by(id=op_id, operation_type="payment"))
        if policy_id is None:
            return  # Unrelated sandbox event.
        lock_policy(db, policy_id)
        op = db.get(PaymentOperation, op_id)
        if kind == "payment_intent.payment_failed":
            # The same Checkout can accept another card after a decline.
            if (obj["metadata"].get("policy_id") == str(policy_id) and obj["amount"] == op.amount_cents
                    and obj["currency"] == "usd" and not any(f["event"] == event["id"] for f in op.failed_attempts)):
                op.failed_attempts = [*op.failed_attempts, {
                    "event": event["id"], "intent": obj["id"],
                    "at": datetime.fromtimestamp(event["created"], timezone.utc).isoformat(),
                }]
            return
        if op.status != "pending" or obj["id"] != op.stripe_checkout_session_id:
            return
        session = stripe.retrieve_session(obj["id"])
        validate_session(op, session)
        if session["status"] == "expired":
            op.status = "expired"
            return
        intent = session.get("payment_intent")
        if session["payment_status"] != "paid":
            if kind == "checkout.session.async_payment_failed":
                op.status = "failed"
            return
        if (session["status"] != "complete" or not intent or intent["status"] != "succeeded"
                or intent["livemode"] is not False or intent["currency"] != "usd"
                or intent["amount_received"] != op.amount_cents):
            raise HTTPException(409, "Stripe settlement could not be verified.")
        op.stripe_payment_intent_id = intent["id"]
        op.status = "succeeded"
        db.flush()  # PostgreSQL verifies a matching successful operation on ledger insert.
        db.add(LedgerEntry(policy_id=policy_id, payment_operation_id=op.id, entry_type="payment",
                           amount_cents=-op.amount_cents, description="Payment received"))
    record("stripe.payment_posted", policy_id=policy_id, operation_id=op_id)
    return policy_id
