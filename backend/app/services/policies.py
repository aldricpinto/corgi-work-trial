from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Coverage, Customer, LedgerEntry, Policy, PolicyEvent
from app.schemas import PolicyCreate, PolicyDetail, PolicySummary
from app.services.calculations import premium
from app.services.ledger import post_premium


def issue(db: Session, data: PolicyCreate, policy_id: UUID, number: str) -> Policy:
    """Flush the four records in dependency order within the caller's transaction."""
    price = premium(data.start_date, data.end_date, data.start_date, data.full_term_premium_cents)
    policy = Policy(id=policy_id, policy_number=number, customer_id=data.customer_id,
                    start_date=data.start_date, end_date=data.end_date)
    db.add(policy)
    db.flush()
    coverage = Coverage(policy_id=policy.id, name=data.coverage_name,
                        full_term_premium_cents=price.full_term_cents, effective_date=data.start_date)
    db.add(coverage)
    db.flush()
    event = PolicyEvent(policy_id=policy.id, coverage_id=coverage.id, event_type="issued",
                        effective_date=data.start_date, actor="broker",
                        details={"coverage_name": coverage.name, "end_date": data.end_date.isoformat(),
                                 "full_term_premium_cents": price.full_term_cents})
    db.add(event)
    db.flush()
    post_premium(db, event, price)
    return policy


def status(policy: Policy, today: date) -> str:
    if policy.cancelled_effective_date and today >= policy.cancelled_effective_date:
        return "cancelled"
    if today < policy.start_date:
        return "upcoming"
    return "expired" if today >= policy.end_date else "active"


def summaries(db: Session, customer_id: UUID | None = None, policy_id: UUID | None = None):
    cash = LedgerEntry.entry_type.in_(("payment", "refund", "refund_reversal"))
    balance = func.sum(LedgerEntry.amount_cents)
    paid = -func.coalesce(func.sum(LedgerEntry.amount_cents).filter(cash), 0)
    query = (select(Policy, Customer, balance, paid)
             .join(Customer, Customer.id == Policy.customer_id)
             .join(LedgerEntry, LedgerEntry.policy_id == Policy.id)
             .group_by(Policy.id, Customer.id).order_by(Policy.created_at.desc()))
    if customer_id is not None:
        query = query.where(Policy.customer_id == customer_id)
    if policy_id is not None:
        query = query.where(Policy.id == policy_id)
    today = date.today()
    return [
        PolicySummary(id=p.id, policy_number=p.policy_number, customer=c,
                      start_date=p.start_date, end_date=p.end_date,
                      cancelled_effective_date=p.cancelled_effective_date, status=status(p, today),
                      balance_cents=due, net_paid_cents=net_paid, net_premium_cents=due + net_paid)
        for p, c, due, net_paid in db.execute(query)
    ]


def detail(db: Session, policy_id: UUID) -> PolicyDetail:
    summary, = summaries(db, policy_id=policy_id)
    coverages = db.scalars(select(Coverage).where(Coverage.policy_id == policy_id)
                           .order_by(Coverage.created_at))
    return PolicyDetail(**summary.model_dump(), coverages=list(coverages))
