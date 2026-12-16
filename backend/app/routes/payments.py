import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.observability import event as record
from app.integrations.stripe import verified_event
from app.models import PaymentOperation
from app.routes.policies import AccessibleID, DB, Viewer
from app.schemas import PaymentView, RefundView
from app.services import accounting, payments, refunds

router = APIRouter()


@router.get("/policies/{policy_id}/payments", response_model=list[PaymentView])
def history(policy_id: AccessibleID, db: DB):
    return db.scalars(select(PaymentOperation).filter_by(policy_id=policy_id, operation_type="payment")
                      .order_by(PaymentOperation.created_at.desc())).all()


@router.post("/policies/{policy_id}/checkout")
def checkout(policy_id: UUID, db: DB, role: Viewer):
    if role != "policyholder":
        raise HTTPException(403, "Policyholder access required")
    url = payments.checkout(db, policy_id)
    record("stripe.checkout", policy_id=policy_id)
    return {"url": url}


@router.post("/policies/{policy_id}/payments/{operation_id}/cancel")
def cancel(policy_id: UUID, operation_id: UUID, db: DB, role: Viewer):
    if role != "policyholder":
        raise HTTPException(403, "Policyholder access required")
    status = payments.cancel(db, policy_id, operation_id)
    record("stripe.checkout_cancel", operation_id=operation_id, status=status)
    return {"status": status}


@router.post("/webhooks/stripe")
async def webhook(request: Request, db: DB):
    try:
        event = verified_event(await request.body(), request.headers.get("stripe-signature", ""))
    except HTTPException:
        record("stripe.webhook_rejected", level=logging.WARNING)
        raise
    if not event["livemode"] and event["type"] in {"refund.created", "refund.updated", "refund.failed"}:
        policy_id = await run_in_threadpool(refunds.webhook, db, event["data"]["object"])
    else:
        policy_id = await run_in_threadpool(payments.process_event, db, event)
    record("stripe.webhook", kind=event["type"], policy_id=policy_id)
    if policy_id:
        await run_in_threadpool(accounting.sync, db, policy_id)
    return {"received": True}


@router.get("/policies/{policy_id}/refunds", response_model=list[RefundView])
def refund_history(policy_id: AccessibleID, db: DB):
    return db.scalars(select(PaymentOperation).filter_by(policy_id=policy_id, operation_type="refund")
                      .order_by(PaymentOperation.updated_at.desc(), PaymentOperation.id)).all()


@router.post("/payments/{operation_id}/retry-refund", response_model=RefundView)
def retry_refund(operation_id: UUID, db: DB, role: Viewer):
    if role != "broker":
        raise HTTPException(403, "Broker access required")
    result = refunds.retry(db, operation_id)
    record("stripe.refund_retry", operation_id=result.id, status=result.status)
    accounting.sync(db, result.policy_id)
    return result
