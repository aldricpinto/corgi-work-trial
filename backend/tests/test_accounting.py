"""All HTTP responses in this file are fixtures. No external transactions."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations import quickbooks as qbo
from app.models import QuickBooksToken
from tests.test_api import application, login
from tests.test_changes import ADD, FIX, confirm, correction, preview
from tests.test_refunds import CANCEL, pay, provider


@pytest.fixture
def mirror(monkeypatch):
    class Sandbox:
        fail = None

        def __init__(self):
            self.posts = {}
            self.calls = []

        def first(self, entity, where):
            return {"value": "1"}

        def post(self, entity, key, **fields):
            assert len(key) <= 50
            self.calls.append(key)
            record = self.posts.setdefault(key, (entity, fields, str(len(self.posts)+1)))
            assert record[:2] == (entity, fields)
            if self.fail == entity:
                raise TimeoutError("private token fixture")
            return record[2]

        def rows(self, entity):
            return [fields for kind, fields, _ in self.posts.values() if kind == entity]

    sandbox = Sandbox()
    monkeypatch.setattr(qbo, "configured", lambda: True)
    monkeypatch.setattr(qbo, "QuickBooks", lambda engine: sandbox)
    return sandbox


def issue(client):
    login(client)
    response = client.post("/policies", json=application(), headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201
    return "/policies/" + response.json()["id"]


def test_customer_and_retry_permissions(client, mirror):
    login(client)
    mirror.fail = "Customer"
    customer = client.post("/customers", json={"business_name": "Tea QA", "email": "a@example.com"}).json()
    path = "/customers/" + customer["id"] + "/sync"
    mirror.fail = None
    assert client.post(path).is_success and client.post(path).is_success
    assert len(mirror.posts) == 1
    assert any(c["quickbooks_customer_id"] == "1" for c in client.get("/customers").json())
    policy = issue(client)
    stmt = client.get(policy + "/statement").json()
    assert stmt["quickbooks_customer_id"] == "2"
    login(client, "policyholder")
    assert client.post(path).status_code == 403
    assert client.post("/ledger/" + stmt["entries"][0]["id"] + "/sync").status_code == 403
    assert "quickbooks" not in client.get(policy + "/statement").text


def test_lost_response_and_dependent_entries(client, mirror, caplog):
    mirror.fail = "Invoice"
    policy = issue(client)
    preview(client, policy + "/endorsements", ADD)
    assert len(mirror.calls) == 2
    confirm(client, policy + "/endorsements", ADD)
    entries = client.get(policy + "/statement").json()["entries"]
    assert [e["quickbooks_sync_status"] for e in entries] == ["failed", "pending"]
    assert len(mirror.rows("Invoice")) == 1
    url = "/ledger/" + entries[-1]["id"] + "/sync"
    assert client.post(url).status_code == 503
    assert "private token fixture" not in caplog.text
    mirror.fail = None
    assert client.post(url).is_success
    calls = len(mirror.calls)
    assert client.post(url).is_success and len(mirror.calls) == calls
    assert len(mirror.rows("Invoice")) == 2
    assert client.get(policy).json()["balance_cents"] == 425493


def test_refund_link_retry_never_resends_cash(client, database, mirror, provider):
    policy = issue(client)
    pay(database, policy, 365000)
    confirm(client, policy + "/endorsements", ADD)
    pay(database, policy, 60493)
    confirm(client, correction(client, policy), FIX)
    assert [p["TotalAmt"] for p in mirror.rows("Payment")] == [3650, Decimal("604.93")]
    # The correction remains unpaid. Applying its credit fails after the credit memo is created.
    mirror.fail = "Payment"
    confirm(client, policy + "/cancellations", CANCEL)
    entries = client.get(policy + "/statement").json()["entries"]
    assert entries[-4]["quickbooks_sync_status"] == "failed"
    assert entries[-1]["running_balance_cents"] == 0
    assert len(provider) == 2 and not mirror.rows("Purchase")
    mirror.fail = None
    assert client.post("/ledger/" + entries[-4]["id"] + "/sync").is_success
    assert len(provider) == 2
    assert [p["Line"][0]["Amount"] for p in mirror.rows("Purchase")] == [Decimal("604.93"), Decimal("594.52")]
    assert len(mirror.rows("CreditMemo")) == 2
    apply, *refunds = mirror.rows("Payment")[2:]
    assert apply["TotalAmt"] == 0
    assert [l["LinkedTxn"][0]["TxnType"] for l in apply["Line"]] == ["Invoice", "CreditMemo"]
    assert apply["Line"][0]["Amount"] == Decimal("23.02")
    assert all(p["TotalAmt"] == 0 for p in refunds)
    assert len(refunds[-1]["Line"]) == 3


def test_negative_correction_and_lost_expense_response(client, database, mirror, provider):
    policy = issue(client)
    pay(database, policy, 365000)
    confirm(client, policy + "/endorsements", ADD)
    pay(database, policy, 60493)
    mirror.fail = "Purchase"
    confirm(client, correction(client, policy), FIX | {"effective_date": "2026-07-08"})
    entry = client.get(policy + "/statement").json()["entries"][-1]
    assert entry["quickbooks_sync_status"] == "failed" and entry["amount_cents"] == 2301
    mirror.fail = None
    assert client.post("/ledger/" + entry["id"] + "/sync").is_success
    assert len(provider) == len(mirror.rows("Purchase")) == len(mirror.rows("CreditMemo")) == 1
    assert mirror.rows("Payment")[-1]["TotalAmt"] == 0


def test_encrypted_grant_rotation_and_concurrent_401(database, monkeypatch):
    for key, value in dict(QBO_REALM_ID="123", QBO_CLIENT_ID="test", QBO_CLIENT_SECRET="dummy",
                           QBO_REFRESH_TOKEN="seed-token").items():
        monkeypatch.setenv(key, value)
    grants = []

    def renew(url, **kwargs):
        grants.append(kwargs["data"]["refresh_token"])
        n = len(grants)
        return SimpleNamespace(status_code=200, json=lambda: dict(
            access_token=f"access-{n}", refresh_token=f"rotated-{n}", expires_in=3600))

    def read(method, url, **kwargs):
        rejected = kwargs["headers"]["Authorization"] == "Bearer access-1"
        return SimpleNamespace(status_code=401 if rejected else 200, content=b'{"ok":true}')

    monkeypatch.setattr(qbo.requests, "post", renew)
    monkeypatch.setattr(qbo.requests, "request", read)
    clients = [qbo.QuickBooks(database) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(pool.map(lambda api: api.request("query")["ok"], clients))
    assert grants == ["seed-token", "rotated-1"]
    with Session(database) as db:
        stored = db.scalar(select(QuickBooksToken.encrypted_grant))
        assert stored and b"rotated-2" not in stored and b"access-2" not in stored
    assert qbo.QuickBooks(database).token == "access-2"


def test_zero_cent_change_does_not_create_a_transaction(client, mirror):
    policy = issue(client)
    confirm(client, policy + "/endorsements", ADD | {"full_term_premium_cents": 1})
    before = len(mirror.calls)
    confirm(client, correction(client, policy), FIX)
    entry = client.get(policy + "/statement").json()["entries"][-1]
    assert entry["amount_cents"] == 0 and entry["quickbooks_sync_status"] == "synced"
    assert len(mirror.calls) == before


def test_reject_incorrect_amount_before_marking_synced(monkeypatch):
    monkeypatch.setenv("QBO_REALM_ID", "123")
    monkeypatch.setattr(qbo, "access_token", lambda *args: "fixture")
    api = qbo.QuickBooks(None)
    response = {"Invoice": {"Id": "12", "CurrencyRef": {"value": "USD"},
                            "CustomerRef": {"value": "1"}, "TotalAmt": Decimal("9.99")}}
    monkeypatch.setattr(api, "request", lambda *args, **kwargs: response)
    with pytest.raises(qbo.SyncError):
        api.post("Invoice", "key", CustomerRef={"value": "1"}, Line=[{"Amount": Decimal("10.00")}])
