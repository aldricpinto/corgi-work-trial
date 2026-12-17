"""Disposable Postgres, verified webhook signatures, stubbed Stripe transport."""
from uuid import uuid4

import pytest
import stripe
from sqlalchemy.orm import Session

from app.integrations import stripe as gateway
from app.models import LedgerEntry, PaymentOperation
from tests.test_changes import ADD, CYBER, FIX, confirm, correction, counts, policy, preview
from tests.test_payments import SECRET, deliver

CANCEL = {"effective_date": "2026-10-01", "reason": "Business closed"}


def pay(database, policy, cents):
    with Session(database) as db, db.begin():
        op = PaymentOperation(policy_id=policy.split("/")[-1], operation_type="payment",
                              amount_cents=cents, status="succeeded", idempotency_key=str(uuid4()),
                              stripe_payment_intent_id="pi_" + uuid4().hex)
        db.add(op)
        db.flush()
        db.add(LedgerEntry(policy_id=op.policy_id, payment_operation_id=op.id, entry_type="payment",
                           amount_cents=-cents, description="Test payment"))
        return op.stripe_payment_intent_id


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    results = {}

    def create(op):
        result = dict(id="re_" + str(op.id), status="succeeded", currency="usd", amount=op.amount_cents,
                      payment_intent=op.stripe_payment_intent_id,
                      charge=dict(livemode=False, payment_intent=op.stripe_payment_intent_id),
                      metadata=dict(policy_id=str(op.policy_id), operation_id=str(op.id)))
        results[result["id"]] = result
        return result

    monkeypatch.setattr(gateway, "request_refund", create)
    monkeypatch.setattr(gateway, "retrieve_refund", results.__getitem__)
    return results


@pytest.mark.parametrize("paid,refunds,due", [
    ("full", [2302, 60493, 59452], 0),
    ("unpaid correction", [60493, 59452], 0),
    ("none", [], 305548),
])
def test_cancellation(client, policy, database, provider, paid, refunds, due):
    intents = []
    if paid != "none":
        intents.append(pay(database, policy, 365000))
    confirm(client, policy + "/endorsements", ADD)
    if paid != "none":
        intents.append(pay(database, policy, 60493))
    path = correction(client, policy)
    confirm(client, path, FIX)
    if paid == "full":
        intents.append(pay(database, policy, 2302))

    url = policy + "/cancellations"
    original = client.get(policy + "/statement").json()["entries"]
    before = counts(database)
    quote = preview(client, url, CANCEL)
    assert counts(database) == before and not provider
    calc = quote["calculation"]
    assert [line["covered_days"] for line in calc["coverages"]] == [273, 99]
    assert (calc["earned_cents"], calc["unearned_cents"]) == (305548, 122247)
    assert calc["offset_cents"] == 122247 - sum(refunds)
    assert calc["refund_cents"] == sum(refunds) and calc["due_cents"] == due
    body = CANCEL | {"preview_token": quote["preview_token"]}
    assert client.post(url, json=body).json() == quote
    assert client.post(url, json=body).status_code == 409
    assert client.post(path + "?preview=true", json=FIX).status_code == 409
    assert client.post(policy + "/endorsements?preview=true", json=ADD).status_code == 409
    assert [r["payment_intent"] for r in provider.values()] == intents[::-1]
    assert [r["amount"] for r in provider.values()] == refunds
    entries = client.get(policy + "/statement").json()["entries"]
    assert entries[:len(original)] == original
    assert [e["amount_cents"] for e in entries[len(original):]] == [-92000, -30247, *refunds]
    client.post("/session", json={"role": "policyholder"})
    assert len(client.get(policy + "/refunds").json()) == len(refunds)
    assert client.get(policy + "/history").json()[-1]["details"] == calc
    detail = client.get(policy).json()
    assert detail["balance_cents"] == due
    assert detail["net_premium_cents"] == 305548 == detail["net_paid_cents"] + due


def test_date_reason_role_and_stale_preview(client, policy, database):
    url = policy + "/cancellations"
    for day in ("2025-12-31", "2027-01-01"):
        assert client.post(url+"?preview=true", json={"effective_date": day}).status_code == 422
    body = CANCEL | {"preview_token": preview(client, url, CANCEL)["preview_token"]}
    assert client.post(url, json=body | {"reason": " "}).status_code == 422
    pay(database, policy, 1000)
    assert client.post(url, json=body).status_code == 409
    client.post("/session", json={"role": "policyholder"})
    assert client.post(url, json=body).status_code == 403
    assert client.post(url+"?preview=true", json=CANCEL).status_code == 403
    assert client.post(f"/payments/{uuid4()}/retry-refund").status_code == 403


def test_negative_correction_then_cancel_before_coverage(client, policy, database, provider):
    pay(database, policy, 365000)
    confirm(client, policy + "/endorsements", ADD)
    intent = pay(database, policy, 60493)
    confirm(client, correction(client, policy), FIX | {"effective_date": "2026-07-08"})
    assert client.get(policy).json()["balance_cents"] == 0
    confirm(client, policy + "/cancellations", CANCEL | {"effective_date": "2026-01-01"})
    assert [r["amount"] for r in provider.values() if r["payment_intent"] == intent] == [2301, 58192]
    assert client.get(policy).json()["net_paid_cents"] == 0


def test_partial_failure_late_reversal_and_retry(client, policy, database, provider):
    pay(database, policy, 300000)
    pay(database, policy, 65000)
    confirm(client, policy + "/cancellations", CANCEL)
    first, second = provider.values()
    assert [first["amount"], second["amount"]] == [65000, 27000]
    assert deliver(client, first, "refund.failed", secret="invalid").status_code == 400
    first.update(status="failed", failure_reason="expired_or_canceled_card")
    for kind in ("refund.failed", "refund.failed", "refund.created"):
        assert deliver(client, first, kind).is_success
    assert client.get(policy).json()["balance_cents"] == -65000
    url = "/payments/" + first["metadata"]["operation_id"] + "/retry-refund"
    retry = client.post(url).json()
    assert retry["status"] == "succeeded" and retry["retry_of_id"] == first["metadata"]["operation_id"]
    assert client.post(url).status_code == 409
    assert len(provider) == 3
    assert deliver(client, second, "refund.updated").is_success
    lines = client.get(policy + "/statement").json()["entries"]
    assert [e["amount_cents"] for e in lines[-4:]] == [65000, 27000, -65000, 65000]
    assert lines[-2]["original_entry_id"] == lines[-4]["id"]
    assert lines[-1]["running_balance_cents"] == 0


def test_pending_timeout_and_duplicate_event(client, policy, database, provider, monkeypatch):
    pay(database, policy, 365000)
    create = gateway.request_refund
    keys = []

    def timeout(op):
        keys.append(op.idempotency_key)
        if len(keys) == 1:
            raise stripe.APIConnectionError("Lost connection")
        result = create(op)
        result["status"] = "pending"
        return result

    monkeypatch.setattr(gateway, "request_refund", timeout)
    confirm(client, policy + "/cancellations", CANCEL)
    pending, = client.get(policy + "/refunds").json()
    url = "/payments/" + pending["id"] + "/retry-refund"
    assert client.post(url).json()["status"] == "pending"
    assert keys[0] == keys[1]
    result, = provider.values()
    result.update(status="succeeded", amount=1)
    assert deliver(client, result, "refund.updated").status_code == 409
    assert client.get(policy).json()["balance_cents"] == -92000
    result.update(amount=92000)
    for _ in range(2):
        assert deliver(client, result, "refund.updated").is_success
    assert client.post(url).status_code == 409
    assert client.get(policy).json()["balance_cents"] == 0


def test_rejected_request_retains_credit(client, policy, database, monkeypatch):
    def reject(op):
        raise stripe.InvalidRequestError("Rejected", param=None, http_status=400)

    monkeypatch.setattr(gateway, "request_refund", reject)
    pay(database, policy, 365000)
    confirm(client, policy + "/cancellations", CANCEL)
    assert client.get(policy + "/refunds").json()[0]["status"] == "failed"
    assert client.get(policy).json()["balance_cents"] == -92000


def test_reservation_rollback_and_concurrent_cancellation(client, policy, database, provider):
    from concurrent.futures import ThreadPoolExecutor
    from fastapi.testclient import TestClient
    from sqlalchemy import event
    from app.main import app

    pay(database, policy, 365000)
    path = policy + "/cancellations"
    body = CANCEL | {"preview_token": preview(client, path, CANCEL)["preview_token"]}
    before = counts(database)

    def fail(*args):
        raise RuntimeError("reservation failed")

    event.listen(PaymentOperation, "before_insert", fail)
    try:
        response = client.post(path, json=body)
        assert response.status_code == 500 and "reservation failed" not in response.text
    finally:
        event.remove(PaymentOperation, "before_insert", fail)
    assert counts(database) == before and not provider
    assert client.get(policy).json()["cancelled_effective_date"] is None

    def submit(_):
        with TestClient(app) as broker:
            broker.post("/session", json={"role": "broker"})
            return broker.post(path, json=body).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [200, 409]
    assert len(provider) == 1
    assert client.get(policy).json()["balance_cents"] == 0


def test_failed_credit_partly_used_before_retry(client, policy, database, provider):
    pay(database, policy, 365000)
    confirm(client, policy + "/endorsements", ADD)
    pay(database, policy, 60493)
    path = correction(client, policy)
    confirm(client, path, FIX | {"effective_date": "2026-07-08"})
    first, = provider.values()
    first["status"] = "failed"
    assert deliver(client, first, "refund.failed").is_success
    price = confirm(client, path, FIX | {"effective_date": "2026-07-02"})
    retry = client.post("/payments/" + first["metadata"]["operation_id"] + "/retry-refund").json()
    assert retry["amount_cents"] == -price["balance_after_cents"] < first["amount"]
    assert client.get(policy).json()["balance_cents"] == 0


@pytest.mark.parametrize("paid,refunds,due", [
    ("full", [2302, 84893, 53452], 0),
    ("unpaid correction", [84893, 53452], 0),
    ("none", [], 311548),
])
def test_multiple_coverage_settlement(client, policy, database, provider, paid, refunds, due):
    if paid != "none":
        pay(database, policy, 365000)
    for coverage in (ADD, CYBER):
        confirm(client, policy + "/endorsements", coverage)
    if paid != "none":
        pay(database, policy, 84893)
    confirm(client, correction(client, policy), FIX)
    if paid == "full":
        pay(database, policy, 2302)

    path = policy + "/cancellations"
    early = preview(client, path, CANCEL | {"effective_date": "2026-08-01"})["calculation"]
    assert early["coverages"][2]["unearned_cents"] == 24400
    calc = confirm(client, path, CANCEL)
    assert [c["covered_days"] for c in calc["coverages"]] == [273, 99, 30]
    assert (calc["earned_cents"], calc["unearned_cents"]) == (311548, 140647)
    assert calc["refund_cents"] == sum(refunds)
    assert [r["amount"] for r in provider.values()] == refunds
    assert client.get(policy).json()["balance_cents"] == due
