from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Customer, LedgerEntry, Policy, PolicyEvent
from app.schemas import Statement, StatementLine
from app.services.calculations import Premium


def post_premium(db: Session, event: PolicyEvent, price: Premium) -> None:
    # Serialize posting order per policy. The caller owns the transaction.
    db.execute(select(Policy.id).where(Policy.id == event.policy_id).with_for_update()).scalar_one()
    db.add(LedgerEntry(
        policy_id=event.policy_id, coverage_id=event.coverage_id, policy_event_id=event.id,
        entry_type="premium", amount_cents=price.amount_cents, description="Policy issued",
        calculation={**jsonable_encoder(price), "rounding": "half_up"},
    ))
    db.flush()


def statement(db: Session, policy_id: UUID, *, broker: bool) -> Statement:
    running = func.sum(LedgerEntry.amount_cents).over(order_by=LedgerEntry.posted_sequence)
    query = (select(LedgerEntry, running).where(LedgerEntry.policy_id == policy_id)
             .order_by(LedgerEntry.posted_sequence))
    lines = []
    for entry, balance in db.execute(query):
        lines.append(StatementLine(
            id=entry.id, posted_sequence=entry.posted_sequence, created_at=entry.created_at,
            coverage_id=entry.coverage_id, policy_event_id=entry.policy_event_id,
            payment_operation_id=entry.payment_operation_id,
            original_entry_id=entry.original_entry_id, entry_type=entry.entry_type,
            description=entry.description, amount_cents=entry.amount_cents,
            running_balance_cents=balance, calculation=entry.calculation,
            quickbooks_sync_status=entry.quickbooks_sync_status if broker else None,
            quickbooks_reference=entry.quickbooks_reference if broker else None,
        ))
    customer_ref = None
    if broker:
        customer_ref = db.scalar(select(Customer.quickbooks_customer_id).join(Policy).where(Policy.id == policy_id))
    return Statement(quickbooks_customer_id=customer_ref, policy_id=policy_id, entries=lines,
                     balance_cents=lines[-1].running_balance_cents if lines else 0)
