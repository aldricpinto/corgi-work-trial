from datetime import date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.observability import event
from app.auth import SUNRISE_ID, current_role, require_broker
from app.database import get_session
from app.models import Coverage, Customer, LedgerEntry, Policy, PolicyEvent
from app.schemas import Cancellation, ChangePreview, Correction, Endorsement
from app.services.changes import change, cancel_policy
from app.schemas import HistoryItem, PolicyCreate, PolicyDetail, PolicySummary, Role, Statement
from app.services import accounting, ledger, policies, refunds

router = APIRouter(prefix="/policies")
DB = Annotated[Session, Depends(get_session)]
Viewer = Annotated[Role, Depends(current_role)]


def accessible_policy(policy_id: UUID, db: DB, role: Viewer) -> UUID:
    query = select(Policy.id).where(Policy.id == policy_id)
    if role == "policyholder":
        query = query.where(Policy.customer_id == SUNRISE_ID)
    if db.scalar(query) is None:
        raise HTTPException(404, "Policy not found")
    return policy_id


AccessibleID = Annotated[UUID, Depends(accessible_policy)]


def issuance_today() -> date:
    return datetime.now(ZoneInfo("America/New_York")).date()


@router.post("", status_code=201, dependencies=[Depends(require_broker)])
def create_policy(data: PolicyCreate, db: DB, idempotency_key: Annotated[UUID, Header()]) -> PolicyDetail:
    if data.start_date < issuance_today():
        raise HTTPException(422, "Start date must be today or later (New York time).")
    # The client reuses this UUID on retries. The primary key prevents a second issuance.
    try:
        with db.begin():
            if db.get(Customer, data.customer_id) is None:
                raise HTTPException(404, "Customer not found")
            number = f"POL-{idempotency_key.hex[:12].upper()}"
            policy = policies.issue(db, data, idempotency_key, number)
            result = policies.detail(db, policy.id)
    except IntegrityError as exc:
        if exc.orig.sqlstate == "23505":
            raise HTTPException(409, "Policy already issued") from exc
        raise
    event("policy.issued", policy_id=result.id)
    accounting.sync(db, result.id)
    return result


@router.get("")
def list_policies(db: DB, role: Viewer) -> list[PolicySummary]:
    return policies.summaries(db, SUNRISE_ID if role == "policyholder" else None)


@router.get("/{policy_id}")
def get_policy(policy_id: AccessibleID, db: DB) -> PolicyDetail:
    return policies.detail(db, policy_id)


@router.get("/{policy_id}/statement", response_model_exclude_none=True)
def statement(policy_id: AccessibleID, db: DB, role: Viewer) -> Statement:
    return ledger.statement(db, policy_id, broker=role == "broker")


@router.get("/{policy_id}/history", response_model=list[HistoryItem])
def history(policy_id: AccessibleID, db: DB):
    return db.scalars(select(PolicyEvent).where(PolicyEvent.policy_id == policy_id)
                      .order_by(PolicyEvent.created_at, PolicyEvent.id)).all()


@router.post("/{policy_id}/endorsements", dependencies=[Depends(require_broker)])
def endorse(policy_id: UUID, data: Endorsement, db: DB, preview: bool = False) -> ChangePreview:
    with db.begin():
        quote = change(db, policy_id, data, preview=preview)
    if not preview:
        event("policy.endorsed", policy_id=policy_id, adjustment_cents=quote.calculation["adjustment_cents"])
        accounting.sync(db, policy_id)
    return quote


coverage_router = APIRouter(prefix="/coverages", dependencies=[Depends(require_broker)])


@coverage_router.post("/{coverage_id}/corrections")
def correct(coverage_id: UUID, data: Correction, db: DB, preview: bool = False) -> ChangePreview:
    with db.begin():
        policy_id = db.scalar(select(Coverage.policy_id).where(Coverage.id == coverage_id))
        if not policy_id:
            raise HTTPException(404, "Coverage not found")
        quote = change(db, policy_id, data, preview=preview, coverage_id=coverage_id)
        ids = [] if preview else refunds.reserve_credit(db, policy_id, quote.calculation)
    refunds.dispatch(db, ids)
    if not preview:
        event("policy.corrected", policy_id=policy_id, adjustment_cents=quote.calculation["adjustment_cents"])
        accounting.sync(db, policy_id)
    return quote


@router.post("/{policy_id}/cancellations", dependencies=[Depends(require_broker)])
def cancel(policy_id: UUID, data: Cancellation, db: DB, preview: bool = False) -> ChangePreview:
    with db.begin():
        quote = cancel_policy(db, policy_id, data, preview)
        ids = [] if preview else refunds.reserve_credit(db, policy_id, quote.calculation)
    refunds.dispatch(db, ids)
    if not preview:
        event("policy.cancelled", policy_id=policy_id, adjustment_cents=quote.calculation["adjustment_cents"])
        accounting.sync(db, policy_id)
    return quote


ledger_router = APIRouter(prefix="/ledger", dependencies=[Depends(require_broker)])


@ledger_router.post("/{entry_id}/sync")
def retry_accounting(entry_id: UUID, db: DB):
    with db.begin():
        policy_id = db.scalar(select(LedgerEntry.policy_id).filter_by(id=entry_id))
        if not policy_id:
            raise HTTPException(404, "Ledger entry not found")
    if not accounting.sync(db, policy_id, retry=True):
        raise HTTPException(503, "QuickBooks sync incomplete. Check the sandbox connection and retry.")
    return {"status": "synced"}
