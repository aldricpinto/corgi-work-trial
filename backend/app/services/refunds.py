"""Reserve refunds with the policy change, then settle each allocation independently."""
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from stripe import InvalidRequestError, StripeError

from app.observability import event
from app.integrations import stripe
from app.models import LedgerEntry, PaymentOperation, Policy
from app.services.calculations import settlement


def remaining_payments(db: Session, policy_id: UUID) -> dict[str, int]:
    # Ledger sequence determines which payment was received last.
    rows = db.execute(select(PaymentOperation).join(
        LedgerEntry, LedgerEntry.payment_operation_id == PaymentOperation.id
    ).where(PaymentOperation.policy_id == policy_id, PaymentOperation.status == "succeeded")
        .order_by(LedgerEntry.posted_sequence)).scalars()
    remaining = {}
    for op in rows:
        if op.operation_type == "payment":
            remaining[str(op.id)] = op.amount_cents
        else:
            remaining[str(op.original_payment_id)] -= op.amount_cents
    return remaining


def reserve(db: Session, allocations: dict[str, int], retry_of: UUID | None = None) -> list[UUID]:
    ids = []
    for payment_id, cents in allocations.items():
        payment = db.get(PaymentOperation, UUID(payment_id))
        op = PaymentOperation(id=uuid4(), policy_id=payment.policy_id, original_payment_id=payment.id,
                              operation_type="refund", amount_cents=cents, status="pending",
                              stripe_payment_intent_id=payment.stripe_payment_intent_id,
                              retry_of_id=retry_of, idempotency_key=str(uuid4()))
        db.add(op)
        ids.append(op.id)
    return ids


def lock_refund(db: Session, op_id: UUID) -> PaymentOperation | None:
    policy_id = db.scalar(select(PaymentOperation.policy_id).filter_by(id=op_id, operation_type="refund"))
    if not policy_id:
        return None
    db.execute(select(Policy.id).where(Policy.id == policy_id).with_for_update())
    return db.get(PaymentOperation, op_id)


def apply_result(db: Session, op: PaymentOperation, result: dict):
    charge = result.get("charge")
    metadata = result.get("metadata") or {}
    if (not result.get("id") or not isinstance(charge, dict) or charge.get("livemode") is not False
            or result.get("status") is None or charge.get("payment_intent") != op.stripe_payment_intent_id
            or result.get("payment_intent") != op.stripe_payment_intent_id
            or result.get("currency") != "usd" or result.get("amount") != op.amount_cents
            or metadata.get("operation_id") != str(op.id)
            or metadata.get("policy_id") != str(op.policy_id)
            or (op.stripe_refund_id and op.stripe_refund_id != result["id"])):
        raise HTTPException(409, "Stripe refund does not match this payment.")
    event("stripe.refund_result", operation_id=op.id, status=result["status"],
          level=logging.WARNING if result["status"] in ("failed", "canceled") else logging.INFO)
    op.stripe_refund_id = result["id"]
    op.failure_reason = None
    if result["status"] in ("failed", "canceled"):
        if op.status == "succeeded":
            # Stripe can report failure after initial success. Restore the credit exactly once.
            posted = db.scalar(select(LedgerEntry).filter_by(payment_operation_id=op.id))
            db.add(LedgerEntry(policy_id=op.policy_id, original_entry_id=posted.id,
                               entry_type="refund_reversal", amount_cents=-op.amount_cents,
                               description=f"Refund failed · Reversal of #{posted.posted_sequence}"))
        op.status = "failed"
        op.failure_reason = result.get("failure_reason") or result["status"]
    elif result["status"] == "succeeded" and op.status == "pending":
        payment = db.scalar(select(LedgerEntry).filter_by(payment_operation_id=op.original_payment_id))
        op.status = "succeeded"
        db.flush()
        db.add(LedgerEntry(policy_id=op.policy_id, original_entry_id=payment.id, payment_operation_id=op.id,
                           entry_type="refund", amount_cents=op.amount_cents,
                           description=f"Refund for payment #{payment.posted_sequence}"))


def dispatch(db: Session, ids: list[UUID]):
    for op_id in ids:
        with db.begin():
            op = lock_refund(db, op_id)
            if op.status != "pending":
                continue
            if not op.stripe_payment_intent_id:
                op.status, op.failure_reason = "failed", "Missing Stripe payment reference"
                continue
            try:
                if op.stripe_refund_id:
                    result = stripe.retrieve_refund(op.stripe_refund_id)
                elif datetime.now(timezone.utc) - op.created_at >= timedelta(hours=24):
                    # Stripe may discard old idempotency keys. Never resend blindly.
                    op.failure_reason = "Reconcile with Stripe before resubmitting"
                    continue
                else:
                    try:
                        result = stripe.request_refund(op)
                    except InvalidRequestError as exc:
                        if exc.http_status != 400:
                            raise
                        event("stripe.refund_rejected", level=logging.WARNING, operation_id=op.id, error=exc)
                        op.status = "failed"
                        op.failure_reason = exc.code or "Stripe rejected this refund request"
                        continue
                apply_result(db, op, result)
            except (StripeError, HTTPException) as exc:
                event("stripe.refund_uncertain", level=logging.WARNING, operation_id=op.id, error=exc)
                # The remote outcome may be unknown. Keep the reservation and key.
                op.failure_reason = "Awaiting verified Stripe response"


def retry(db: Session, op_id: UUID):
    with db.begin():
        op = lock_refund(db, op_id)
        if not op:
            raise HTTPException(404, "Refund not found")
        if op.status == "succeeded" or db.scalar(select(PaymentOperation.id).filter_by(retry_of_id=op.id)):
            raise HTTPException(409, "This refund already succeeded or was retried.")
        ids = [op.id]
        if op.status == "failed":
            # A terminal failure needs a new key. Never retry its successful siblings.
            remaining = remaining_payments(db, op.policy_id)
            key = str(op.original_payment_id)
            reserved = db.scalars(select(PaymentOperation).filter_by(
                policy_id=op.policy_id, operation_type="refund", status="pending")).all()
            outstanding = sum(db.scalars(select(LedgerEntry.amount_cents).filter_by(policy_id=op.policy_id)))
            credit = -outstanding - sum(r.amount_cents for r in reserved)
            available = remaining[key] - sum(r.amount_cents for r in reserved
                                             if r.original_payment_id == op.original_payment_id)
            cents = min(credit, available, op.amount_cents)
            if cents <= 0:
                raise HTTPException(409, "The refundable amount has changed.")
            ids = reserve(db, {key: cents}, retry_of=op.id)
    dispatch(db, ids)
    return db.get(PaymentOperation, ids[0])


def webhook(db: Session, obj: dict):
    try:
        op_id = UUID((obj.get("metadata") or {}).get("operation_id", ""))
    except ValueError:
        return
    with db.begin():
        op = lock_refund(db, op_id)
        if op and op.status != "failed":
            apply_result(db, op, stripe.retrieve_refund(obj["id"]))
            return op.policy_id


def reserve_credit(db: Session, policy_id: UUID, calculation: dict) -> list[UUID]:
    if calculation["balance_after_cents"] >= 0 or calculation["adjustment_cents"] >= 0:
        return []
    db.flush()
    net_premium = sum(db.scalars(select(LedgerEntry.amount_cents).where(
        LedgerEntry.policy_id == policy_id, LedgerEntry.entry_type.not_in(("payment", "refund", "refund_reversal")))))
    _, allocations = settlement(net_premium, remaining_payments(db, policy_id))
    if sum(allocations.values()) != -calculation["balance_after_cents"]:
        raise HTTPException(409, "Reconcile the policy payments before issuing a refund.")
    return reserve(db, allocations)
