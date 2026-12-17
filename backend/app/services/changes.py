"""Read-only previews and atomic changes share one pricing path."""
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Coverage, LedgerEntry, PaymentOperation, Policy, PolicyEvent
from app.schemas import Cancellation, ChangePreview, Correction, Endorsement
from app.services.calculations import adjust, premium
from app.services.payments import expire_checkout

STALE = "Policy or checkout changed. Refresh the preview before confirming."


def context(db: Session, policy_id: UUID, preview: bool):
    # Readers can preview together. Confirmations serialize with Checkout and webhooks.
    policy = db.scalar(select(Policy).where(Policy.id == policy_id).with_for_update(read=preview))
    if not policy:
        raise HTTPException(404, "Policy not found")
    if policy.cancelled_effective_date:
        raise HTTPException(409, "Cancelled policies cannot be changed.")

    entries = db.scalars(select(LedgerEntry).filter_by(policy_id=policy_id)
                         .order_by(LedgerEntry.posted_sequence)).all()
    balance = sum(e.amount_cents for e in entries)
    pending = db.scalar(select(PaymentOperation).filter_by(
        policy_id=policy_id, operation_type="payment", status="pending"))
    if db.scalar(select(PaymentOperation.id).filter_by(
            policy_id=policy_id, operation_type="refund", status="pending")):
        raise HTTPException(409, "Resolve pending refunds before changing coverage.")
    return policy, entries, balance, pending


def review(data, preview, calculation, version, pending):
    token = hashlib.sha256(json.dumps([*version, pending.id if pending else None, calculation],
                                       default=str, sort_keys=True).encode()).hexdigest()
    quote = ChangePreview(calculation=calculation, pending_checkout=pending is not None, preview_token=token)
    if preview:
        return quote
    if data.preview_token != token:
        raise HTTPException(409, STALE)
    if pending and calculation["adjustment_cents"]:
        expire_checkout(pending)
        if pending.status == "pending":
            raise HTTPException(409, "Payment submitted. Wait for Stripe confirmation, then preview again.")
    return quote


def change(db: Session, policy_id: UUID, data: Endorsement | Correction, *,
           preview: bool, coverage_id: UUID | None = None) -> ChangePreview:
    policy, entries, balance, pending = context(db, policy_id, preview)
    previous = original = coverage = reason = None
    term = policy.start_date, policy.end_date

    try:
        if isinstance(data, Endorsement):
            name = data.coverage_name
            # Confirmation holds the policy lock, so concurrent additions see prior commits.
            names = db.scalars(select(Coverage.name).where(Coverage.policy_id == policy_id))
            if any(existing.strip().casefold() == name.casefold() for existing in names):
                raise HTTPException(409, "This policy already has coverage with that name. Choose another name.")
            revised = premium(*term, data.effective_date, data.full_term_premium_cents)
            delta = revised.amount_cents
            if not delta:
                raise HTTPException(422, "The additional premium rounds to zero cents.")
        else:
            coverage = db.get(Coverage, coverage_id)
            if not coverage or coverage.policy_id != policy_id:
                raise HTTPException(404, "Coverage not found")
            reason = data.reason
            if not preview and not reason:
                raise HTTPException(422, "Enter a reason for the correction.")
            name = coverage.name
            charges = [e for e in entries if e.coverage_id == coverage.id
                       and e.entry_type in ("premium", "endorsement", "adjustment")]
            original = charges[0]
            previous = premium(*term, coverage.effective_date, coverage.full_term_premium_cents)
            if not preview and previous.effective_date == data.effective_date:
                raise HTTPException(409, STALE)
            result = adjust(previous, sum(e.amount_cents for e in charges),
                            new_effective_date=data.effective_date)
            revised, delta = result.revised, result.adjustment_cents
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    calculation = {
        **jsonable_encoder(revised), "rounding": "half_up",
        "previous": jsonable_encoder(previous), "adjustment_cents": delta,
        "balance_before_cents": balance, "balance_after_cents": balance + delta,
        "original_sequence": original.posted_sequence if original else None,
    }
    # The ledger ID also changes on a zero-cent correction or a round trip back to the same price.
    quote = review(data, preview, calculation, [policy.id, coverage_id, name, entries[-1].id], pending)
    if preview:
        return quote

    if coverage is None:
        coverage = Coverage(policy_id=policy_id, name=name, effective_date=data.effective_date,
                            full_term_premium_cents=revised.full_term_cents)
        db.add(coverage)
        db.flush()
    else:
        coverage.effective_date = data.effective_date
    event = PolicyEvent(
        policy_id=policy_id, coverage_id=coverage.id, actor="broker", reason=reason,
        event_type="corrected" if original else "endorsed", effective_date=data.effective_date,
        details={"coverage_name": name, "previous_effective_date": previous.effective_date.isoformat()
                 if previous else None, "adjustment_cents": delta},
    )
    db.add(event)
    db.flush()
    db.add(LedgerEntry(
        policy_id=policy_id, coverage_id=coverage.id, policy_event_id=event.id,
        original_entry_id=original.id if original else None,
        description=f"{name} · Date correction" if original else f"{name} added",
        entry_type="adjustment" if original else "endorsement",
        amount_cents=delta, calculation=calculation,
    ))
    return quote


def cancel_policy(db: Session, policy_id: UUID, data: Cancellation, preview: bool) -> ChangePreview:
    policy, entries, balance, pending = context(db, policy_id, preview)
    if not preview and not data.reason:
        raise HTTPException(422, "Enter a reason for cancellation.")
    lines = []
    for coverage in db.scalars(select(Coverage).filter_by(policy_id=policy_id).order_by(Coverage.created_at)):
        charges = [e for e in entries if e.coverage_id == coverage.id
                   and e.entry_type in ("premium", "endorsement", "adjustment")]
        billed = sum(e.amount_cents for e in charges)
        current = premium(policy.start_date, policy.end_date, coverage.effective_date,
                          coverage.full_term_premium_cents)
        try:
            result = adjust(current, billed, cancellation_date=data.effective_date)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        lines.append({
            **jsonable_encoder(result.revised), "name": coverage.name, "coverage_id": str(coverage.id),
            "original_entry_id": str(charges[0].id), "original_sequence": charges[0].posted_sequence,
            "billed_cents": billed, "unearned_cents": -result.adjustment_cents,
        })
    credit = sum(line["unearned_cents"] for line in lines)
    earned = sum(line["amount_cents"] for line in lines)
    calculation = {
        "cancellation_date": data.effective_date.isoformat(), "coverages": lines,
        "earned_cents": earned, "unearned_cents": credit, "adjustment_cents": -credit,
        "balance_before_cents": balance, "balance_after_cents": balance - credit,
        "offset_cents": min(max(balance, 0), credit), "refund_cents": max(0, credit - balance),
        "due_cents": max(0, balance - credit), "rounding": "half_up",
    }
    quote = review(data, preview, calculation, [policy.id, entries[-1].id], pending)
    if preview:
        return quote
    policy.cancelled_effective_date = data.effective_date
    event = PolicyEvent(policy_id=policy_id, actor="broker", event_type="cancelled",
                        reason=data.reason, effective_date=data.effective_date, details=calculation)
    db.add(event)
    db.flush()
    for line in lines:
        db.add(LedgerEntry(
            policy_id=policy_id, policy_event_id=event.id, coverage_id=UUID(line["coverage_id"]),
            original_entry_id=UUID(line["original_entry_id"]), entry_type="cancellation_credit",
            amount_cents=-line["unearned_cents"], description=line["name"] + " · Cancellation credit",
            calculation={**line, "rounding": "half_up", "adjustment_cents": -line["unearned_cents"]},
        ))
    return quote
