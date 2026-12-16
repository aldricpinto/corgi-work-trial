"""Local PostgreSQL tests with signed fixtures and a stubbed Stripe transport."""
import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
import stripe
from fastapi.testclient import TestClient

from app.auth import SUNRISE_ID
from app.integrations import stripe as gateway
from app.main import app

SECRET = "whsec_unit_test_only"


@pytest.fixture
def policy(client):
    client.post("/session", json={"role": "broker"})
    response = client.post("/policies", headers={"Idempotency-Key": str(uuid4())}, json={
        "customer_id": str(SUNRISE_ID), "coverage_name": "QA only",
        "start_date": "2026-01-01", "end_date": "2027-01-01", "full_term_premium_cents": 1234,
    })
    client.post("/session", json={"role": "policyholder"})
    return "/policies/" + response.json()["id"]


@pytest.fixture
def checkout(monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fixture")
    sessions = {}

    def create(op, number):
        sid = "cs_test_" + str(op.id)
        assert op.amount_cents == 1234
        assert sid not in sessions
        sessions[sid] = {
            "id": sid, "mode": "payment", "currency": "usd", "amount_total": op.amount_cents,
            "livemode": False, "status": "open", "payment_status": "unpaid", "payment_intent": None,
            "url": "https://checkout.stripe.com/" + sid,
            "metadata": {"operation_id": str(op.id), "policy_id": str(op.policy_id)},
        }
        return sessions[sid]

    def expire(sid):
        sessions[sid]["status"] = "expired"
        return sessions[sid]

    monkeypatch.setattr(gateway, "create_session", create)
    monkeypatch.setattr(gateway, "retrieve_session", sessions.__getitem__)
    monkeypatch.setattr(gateway, "expire_session", expire)
    return sessions


def deliver(client, obj, kind="checkout.session.completed", *, secret=SECRET, age=0, event_id="evt_1"):
    now = int(time.time()) - age
    body = json.dumps({"id": event_id, "object": "event", "type": kind, "created": now,
                       "livemode": False, "data": {"object": obj}}).encode()
    signature = hmac.new(secret.encode(), str(now).encode() + b"." + body, hashlib.sha256).hexdigest()
    return client.post("/webhooks/stripe", content=body,
                       headers={"Stripe-Signature": f"t={now},v1={signature}"})


def paid(session):
    session.update(status="complete", payment_status="paid", payment_intent={
        "id": "pi_fixture", "currency": "usd", "amount_received": 1234,
        "status": "succeeded", "livemode": False,
    })


def test_payment_and_duplicate_events(client, policy, checkout):
    response = client.post(policy + "/checkout", json={"amount_cents": 1})
    session, = checkout.values()
    assert response.json()["url"] == session["url"]
    assert client.post(policy + "/checkout").json() == response.json()
    # A signed event claiming payment is insufficient when the API still reports unpaid.
    assert deliver(client, session | {"payment_status": "paid"}).is_success
    assert client.get(policy).json()["balance_cents"] == 1234
    paid(session)
    for event_id in ("evt_1", "evt_1", "evt_2"):
        assert deliver(client, session, event_id=event_id).is_success
    operation, = client.get(policy + "/payments").json()
    assert operation["status"] == "succeeded"
    assert operation["stripe_payment_intent_id"] == "pi_fixture"
    assert operation["stripe_checkout_session_id"] == session["id"]
    charge, payment = client.get(policy + "/statement").json()["entries"]
    assert charge["amount_cents"] == 1234
    assert payment["payment_operation_id"] == operation["id"]
    assert payment["amount_cents"] == -1234 and payment["running_balance_cents"] == 0
    assert client.get(policy).json()["net_paid_cents"] == 1234
    assert client.post(policy + "/checkout").status_code == 409


def test_decline_then_retry(client, policy, checkout):
    client.post(policy + "/checkout")
    session, = checkout.values()
    intent = {"id": "pi_fixture", "amount": 1234, "currency": "usd", "metadata": session["metadata"]}
    for _ in range(2):
        assert deliver(client, intent, "payment_intent.payment_failed").is_success
    op, = client.get(policy + "/payments").json()
    assert op["status"] == "pending" and len(op["failed_attempts"]) == 1
    assert client.get(policy).json()["balance_cents"] == 1234
    paid(session)
    assert deliver(client, session, event_id="evt_2").is_success
    op, = client.get(policy + "/payments").json()
    assert op["status"] == "succeeded" and len(op["failed_attempts"]) == 1


@pytest.mark.parametrize("outcome", ["cancelled", "expired", "failed"])
def test_unsettled_checkout_allows_new_attempt(client, policy, checkout, outcome):
    client.post(policy + "/checkout")
    session, = checkout.values()
    if outcome == "cancelled":
        path = policy + "/payments/" + session["metadata"]["operation_id"] + "/cancel"
        assert client.post(path).json()["status"] == "cancelled"
        assert session["status"] == "expired"
        assert deliver(client, session, "checkout.session.expired").is_success
    elif outcome == "expired":
        session["status"] = "expired"
        assert deliver(client, session, "checkout.session.expired").is_success
    else:
        session["status"] = "complete"
        assert deliver(client, session, "checkout.session.async_payment_failed").is_success
    assert client.get(policy + "/payments").json()[0]["status"] == outcome
    assert client.get(policy).json()["balance_cents"] == 1234
    assert client.post(policy + "/checkout").is_success and len(checkout) == 2


def test_bad_session_and_signature_never_post(client, policy, checkout):
    client.post(policy + "/checkout")
    session, = checkout.values()
    paid(session)
    assert deliver(client, session, secret="wrong").status_code == 400
    assert deliver(client, session, age=600).status_code == 400
    assert client.post("/webhooks/stripe", content=b"{}").status_code == 400
    for key, value in [("currency", "eur"), ("amount_total", 1233), ("livemode", True)]:
        original = session[key]
        session[key] = value
        assert deliver(client, session).status_code == 409
        session[key] = original
    session["payment_intent"]["amount_received"] = 1
    assert deliver(client, session).status_code == 409
    assert client.get(policy).json()["balance_cents"] == 1234


def test_access(client, policy, checkout):
    client.post("/session", json={"role": "broker"})
    assert client.post(policy + "/checkout").status_code == 403
    assert client.get(policy + "/payments").is_success
    assert client.post(policy + f"/payments/{uuid4()}/cancel").status_code == 403
    client.delete("/session")
    assert client.post(policy + "/checkout").status_code == 401
    client.post("/session", json={"role": "policyholder"})
    assert client.post(f"/policies/{uuid4()}/checkout").status_code == 404
    assert not checkout


def test_uncertain_network_result_reuses_key(client, policy, checkout, monkeypatch):
    create = gateway.create_session
    keys = []

    def timeout_once(op, number):
        keys.append(op.idempotency_key)
        if len(keys) == 1:
            raise stripe.APIConnectionError("timeout")
        return create(op, number)

    monkeypatch.setattr(gateway, "create_session", timeout_once)
    assert client.post(policy + "/checkout").status_code == 502
    assert client.post(policy + "/checkout").is_success
    assert keys[0] == keys[1]


def test_parallel_checkout_and_webhooks(policy, checkout):
    def submit(_):
        with TestClient(app) as browser:
            browser.post("/session", json={"role": "policyholder"})
            return browser.post(policy + "/checkout").json()["url"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(submit, range(2)))) == 1
        session, = checkout.values()
        paid(session)

        def notify(_):
            with TestClient(app) as browser:
                return deliver(browser, session).status_code

        assert list(pool.map(notify, range(2))) == [200, 200]
    with TestClient(app) as browser:
        browser.post("/session", json={"role": "broker"})
        assert len(browser.get(policy + "/statement").json()["entries"]) == 2


def test_invalid_configuration_cannot_reserve_checkout(client, policy, checkout, monkeypatch):
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET")
    assert client.post(policy + "/checkout").status_code == 503
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_rejected")
    assert client.post(policy + "/checkout").status_code == 503
    assert client.get(policy + "/payments").json() == []
    assert not checkout
