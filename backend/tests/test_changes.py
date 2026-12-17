"""Coverage changes on a separate policy in a disposable PostgreSQL schema."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.auth import SUNRISE_ID
from app.integrations import stripe
from app.main import app
from app.models import Coverage, LedgerEntry, PaymentOperation, PolicyEvent

ADD = {"coverage_name": "Equipment", "effective_date": "2026-07-01", "full_term_premium_cents": 120_000}
FIX = {"effective_date": "2026-06-24", "reason": "Confirmed by signed agreement"}


@pytest.fixture
def policy(client):
    client.post("/session", json={"role": "broker"})
    response = client.post("/policies", headers={"Idempotency-Key": str(uuid4())}, json={
        "customer_id": str(SUNRISE_ID), "coverage_name": "General liability",
        "start_date": "2026-01-01", "end_date": "2027-01-01", "full_term_premium_cents": 365_000,
    })
    return "/policies/" + response.json()["id"]


def preview(client, path, data):
    response = client.post(path + "?preview=true", json=data)
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, path, data):
    quote = preview(client, path, data)
    response = client.post(path, json=data | {"preview_token": quote["preview_token"]})
    assert response.status_code == 200 and response.json() == quote
    return quote["calculation"]


def correction(client, policy):
    coverage = client.get(policy).json()["coverages"][1]
    return f"/coverages/{coverage['id']}/corrections"


def counts(database):
    with Session(database) as db:
        return [db.scalar(select(func.count()).select_from(model))
                for model in (Coverage, PolicyEvent, LedgerEntry, PaymentOperation)]


def test_preview_and_repeated_corrections(client, policy, database, monkeypatch):
    monkeypatch.setattr("app.routes.policies.issuance_today", lambda: date(2026, 7, 22))
    path = policy + "/endorsements"
    before = counts(database)
    assert preview(client, path, ADD)["calculation"]["amount_cents"] == 60_493
    assert counts(database) == before
    confirm(client, path, ADD)
    path = correction(client, policy)
    before = counts(database)
    snapshot = client.get(policy + "/statement").json()["entries"][1]
    quote = preview(client, path, FIX)
    assert counts(database) == before
    assert client.get(policy).json()["coverages"][1]["effective_date"] == "2026-07-01"
    for day, amount, delta in [("2026-06-24", 62_795, 2_302), ("2026-07-08", 58_192, -4_603),
                               ("2026-07-01", 60_493, 2_301)]:
        price = confirm(client, path, FIX | {"effective_date": day})
        assert (price["amount_cents"], price["adjustment_cents"]) == (amount, delta)
        assert price["balance_after_cents"] == 365_000 + amount
    assert client.post(path, json=FIX | {"preview_token":quote["preview_token"]}).status_code == 409
    client.post("/session", json={"role": "policyholder"})
    entries = client.get(policy + "/statement").json()["entries"]
    assert entries[1] == {k: v for k, v in snapshot.items() if k != "quickbooks_sync_status"}
    assert all(e["original_entry_id"] == snapshot["id"] for e in entries[2:])
    assert entries[2]["calculation"] == quote["calculation"]
    assert entries[2]["calculation"]["previous"]["covered_days"] == 184
    events = client.get(policy + "/history").json()
    assert events[2]["reason"] == FIX["reason"]
    assert events[2]["details"]["previous_effective_date"] == "2026-07-01"


def test_validation_and_access(client, policy):
    add = policy + "/endorsements"
    for patch in [{"full_term_premium_cents": 0}, {"full_term_premium_cents": 1.5},
                  {"effective_date":"2027-01-01"}, {"coverage_name":" "}]:
        assert client.post(add + "?preview=true", json=ADD | patch).status_code == 422
    assert client.post(add, json=ADD).status_code == 409
    confirm(client, add, ADD)
    path = correction(client, policy)
    for day in ["2025-12-31", "2027-01-01", "2026-02-29", "2026-07-01"]:
        assert client.post(path + "?preview=true", json=FIX | {"effective_date": day}).status_code == 422
    token = preview(client, path, FIX)["preview_token"]
    assert client.post(path, json=FIX | {"preview_token": token, "reason":" "}).status_code == 422
    assert client.post(path, json=FIX | {"preview_token": token, "effective_date":"2026-06-23"}).status_code == 409
    client.post("/session", json={"role":"policyholder"})
    for route, data in [(add, ADD), (path, FIX)]:
        for suffix in ["", "?preview=true"]:
            assert client.post(route + suffix, json=data).status_code == 403


def test_concurrent_duplicate_confirmations(client, policy):
    def submit(args):
        path, payload = args
        with TestClient(app) as broker:
            broker.post("/session", json={"role":"broker"})
            return broker.post(path, json=payload).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        for data in (ADD, FIX):
            path = policy + "/endorsements" if data == ADD else correction(client, policy)
            payload = data | {"preview_token": preview(client, path, data)["preview_token"]}
            assert sorted(pool.map(submit, [(path, payload)] * 2)) == [200, 409]
    assert len(client.get(policy + "/statement").json()["entries"]) == 3


def test_rollback_on_ledger_error(client, policy, database):
    def fail(*args):
        raise RuntimeError("posting failed")

    for data in (ADD, FIX):
        path = policy + "/endorsements" if data == ADD else correction(client, policy)
        before = counts(database)
        original = client.get(policy).json()
        event.listen(LedgerEntry, "before_insert", fail)
        try:
            token = preview(client, path, data)["preview_token"]
            response = client.post(path, json=data | {"preview_token": token})
            assert response.status_code == 500 and "posting failed" not in response.text
        finally:
            event.remove(LedgerEntry, "before_insert", fail)
        assert counts(database) == before and client.get(policy).json() == original
        confirm(client, path, data)


def test_checkout_safety(client, policy, database, monkeypatch):
    path = policy + "/endorsements"
    old = preview(client, path, ADD)
    with Session(database) as db, db.begin():
        op = PaymentOperation(policy_id=policy.split("/")[-1], operation_type="payment",
                              amount_cents=365_000, status="pending", idempotency_key="fixture")
        db.add(op)
        db.flush()
        oid = op.id
    assert client.post(path, json=ADD | {"preview_token": old["preview_token"]}).status_code == 409
    session = {"metadata":{"operation_id":str(oid),"policy_id":policy.split("/")[-1]},
               "id":"cs_test_fixture","status":"complete","mode":"payment","currency":"usd",
               "payment_status":"paid","amount_total":365_000,"livemode":False}
    calls = []

    def retrieve(sid):
        calls.append(sid)
        return session

    monkeypatch.setattr(stripe, "retrieve_session", retrieve)
    monkeypatch.setattr(stripe, "expire_session", lambda sid: session | {"status":"expired"})
    quote = preview(client, path, ADD)
    assert quote["pending_checkout"] and not calls
    data = ADD | {"preview_token": quote["preview_token"]}
    assert client.post(path, json=data).status_code == 409  # Session creation still uncertain.
    with Session(database) as db, db.begin():
        db.get(PaymentOperation, oid).stripe_checkout_session_id = session["id"]
    assert client.post(path, json=data).status_code == 409  # Already submitted.
    assert client.get(policy).json()["balance_cents"] == 365_000
    session.update(status="open", payment_status="unpaid")
    assert client.post(path, json=data).is_success
    assert client.get(policy + "/payments").json()[0]["status"] == "cancelled"


def test_paid_policy_credit_and_stale_payment(client, policy, database):
    confirm(client, policy + "/endorsements", ADD)
    path = correction(client, policy)
    old = preview(client, path, FIX)
    with Session(database) as db, db.begin():
        op = PaymentOperation(policy_id=policy.split("/")[-1], operation_type="payment",
                              amount_cents=425_493, status="succeeded", idempotency_key="fixture")
        db.add(op)
        db.flush()
        db.add(LedgerEntry(policy_id=op.policy_id, payment_operation_id=op.id, entry_type="payment",
                           amount_cents=-op.amount_cents, description="Local test payment"))
    assert client.post(path, json=FIX | {"preview_token": old["preview_token"]}).status_code == 409
    assert confirm(client, path, FIX)["balance_after_cents"] == 2_302
    credit = confirm(client, path, FIX | {"effective_date":"2026-07-08"})
    assert credit["balance_after_cents"] == -2_301
    assert len(client.get(policy + "/payments").json()) == 1


def test_zero_cent_correction_still_records_new_date(client, policy):
    confirm(client, policy + "/endorsements", ADD | {"full_term_premium_cents": 1})
    path = correction(client, policy)
    change = confirm(client, path, FIX)
    assert change["adjustment_cents"] == 0
    assert client.get(policy).json()["balance_cents"] == 365_001
    assert client.get(policy + "/history").json()[-1]["effective_date"] == FIX["effective_date"]
    assert client.get(policy + "/statement").json()["entries"][-1]["amount_cents"] == 0


CYBER = {"coverage_name": "Cyber liability", "effective_date": "2026-09-01", "full_term_premium_cents": 73000}


def test_multiple_coverages_reprice_independently(client, policy):
    add = policy + "/endorsements"
    confirm(client, add, ADD)
    for name in ("General liability", "  EQUIPMENT  ", "equipment"):
        response = client.post(add + "?preview=true", json=CYBER | {"coverage_name": name})
        assert response.status_code == 409 and "name" in response.json()["detail"]
    equipment = correction(client, policy)
    stale = preview(client, equipment, FIX)
    assert confirm(client, add, CYBER)["amount_cents"] == 24400
    assert client.post(equipment, json=FIX | {"preview_token": stale["preview_token"]}).status_code == 409
    original = client.get(policy).json()
    base, _, cyber = original["coverages"]
    assert original["net_premium_cents"] == 449893
    assert confirm(client, equipment, FIX)["adjustment_cents"] == 2302
    revised = client.get(policy).json()
    assert revised["net_premium_cents"] == 452195
    assert revised["coverages"][::2] == [base, cyber]
    cyber_path = f"/coverages/{cyber['id']}/corrections"
    for path, day, delta in [(cyber_path, "2026-09-08", -1400), (equipment, "2026-07-01", -2302),
                             (cyber_path, "2026-09-01", 1400)]:
        assert confirm(client, path, FIX | {"effective_date": day})["adjustment_cents"] == delta
    assert client.get(policy).json() == original
    entries = client.get(policy + "/statement").json()["entries"]
    assert [e["original_entry_id"] for e in entries[3:]] == [entries[1]["id"], entries[2]["id"]] * 2


def test_concurrent_duplicate_names(client, policy):
    path = policy + "/endorsements"
    confirm(client, path, ADD)
    def submit(data):
        with TestClient(app) as browser:
            browser.post("/session", json={"role": "broker"})
            return browser.post(path, json=data).status_code

    requests = []
    for name in ("Cyber liability", "  CYBER LIABILITY "):
        data = CYBER | {"coverage_name": name}
        requests.append(data | {"preview_token": preview(client, path, data)["preview_token"]})
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, requests)) == [200, 409]
    assert len(client.get(policy).json()["coverages"]) == 3
    assert len(client.get(policy + "/statement").json()["entries"]) == 3
