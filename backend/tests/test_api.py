from datetime import date, datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import SUNRISE_ID
from app.models import Coverage, LedgerEntry, Policy, PolicyEvent
from app.routes.policies import issuance_today
from app.services import policies
from seed import POLICY_ID, seed

SUNRISE = f"/policies/{POLICY_ID}"


def login(client, role="broker"):
    response = client.post("/session", json={"role": role})
    assert response.status_code == 200
    assert client.get("/session").json() == {"role": role}


def application(customer_id=SUNRISE_ID):
    return {"customer_id": str(customer_id), "coverage_name": "General liability",
            "start_date": "2026-01-01", "end_date": "2027-01-01", "full_term_premium_cents": 365_000}


def test_issuance_day_uses_new_york_time():
    with patch("app.routes.policies.datetime") as clock:
        instant = datetime(2026, 1, 2, 4, 59, tzinfo=timezone.utc)
        clock.now.side_effect = instant.astimezone
        assert issuance_today() == date(2026, 1, 1)
        clock.now.side_effect = instant.replace(hour=5, minute=0).astimezone
        assert issuance_today() == date(2026, 1, 2)


def test_new_policy_dates(client):
    login(client)
    for start, end, expected in [
        ("2025-12-31", "2026-01-02", 422),
        ("2026-01-02", "2026-01-01", 422),
        ("2026-01-02", "2026-01-02", 422),
        ("2026-01-01", "2026-01-02", 201),
        ("2026-01-02", "2026-02-01", 201),
    ]:
        data = application() | {"start_date": start, "end_date": end}
        response = client.post("/policies", json=data, headers={"Idempotency-Key": str(uuid4())})
        assert response.status_code == expected
    assert len(client.get("/policies").json()) == 3  # Seed and two valid policies.


def test_issue_and_read_statement_and_history(client):
    login(client)
    response = client.post("/customers", json={"business_name": "Atlas Design", "email": "a@example.com"})
    assert response.status_code == 201
    customer = response.json()
    assert len(client.get("/customers").json()) == 2
    data = application(customer["id"])
    key = str(uuid4())
    headers = {"Idempotency-Key": key}
    response = client.post("/policies", json=data, headers=headers)
    assert response.status_code == 201, response.text
    policy = response.json()
    assert policy["id"] == key
    assert policy["customer"] == customer
    assert policy["balance_cents"] == policy["net_premium_cents"] == 365_000
    assert policy["net_paid_cents"] == 0
    coverage, = policy["coverages"]
    assert coverage["name"] == "General liability"
    assert coverage["effective_date"] == data["start_date"]

    assert client.post("/policies", json=data, headers=headers).status_code == 409
    assert len(client.get("/policies").json()) == 2
    url = f"/policies/{key}"
    assert client.get(url).json() == policy
    event, = client.get(url + "/history").json()
    assert event["event_type"] == "issued" and event["actor"] == "broker"
    statement = client.get(url + "/statement").json()
    line, = statement["entries"]
    assert line["policy_event_id"] == event["id"]
    assert line["coverage_id"] == coverage["id"] == event["coverage_id"]
    assert line["amount_cents"] == line["running_balance_cents"] == statement["balance_cents"] == 365_000
    assert line["quickbooks_sync_status"] == "pending"
    assert line["calculation"] == {
        "term_start": "2026-01-01", "term_end": "2027-01-01", "effective_date": "2026-01-01",
        "full_term_cents": 365_000, "covered_days": 365, "term_days": 365, "amount_cents": 365_000,
        "cancellation_date": None, "rounding": "half_up",
    }


def test_role_and_customer_boundaries(client):
    assert client.get("/policies").status_code == 401
    assert client.get(SUNRISE + "/history").status_code == 401
    assert client.post("/session", json={"role": "admin"}).status_code == 422
    assert client.post("/session", json={"role": "policyholder", "customer_id": str(uuid4())}).status_code == 422
    login(client)
    other = client.post("/customers", json={"business_name": "North Bakery", "email": "n@example.com"}).json()
    headers = {"Idempotency-Key": str(uuid4())}
    other_policy = client.post("/policies", json=application(other["id"]), headers=headers).json()
    login(client, "policyholder")
    own, = client.get("/policies").json()
    assert own["customer"]["business_name"] == "Sunrise Coffee LLC"
    for suffix in ["", "/history", "/statement"]:
        assert client.get(SUNRISE + suffix).status_code == 200
        assert client.get(f"/policies/{other_policy['id']}{suffix}").status_code == 404
    line, = client.get(SUNRISE + "/statement").json()["entries"]
    assert "quickbooks_sync_status" not in line
    assert client.get("/customers").status_code == 403
    assert client.post("/customers", json={"business_name": "A", "email": "a@example.com"}).status_code == 403
    assert client.post("/policies", json=application(), headers=headers).status_code == 403
    assert client.delete("/session").status_code == 204
    assert client.get(SUNRISE).status_code == 401
    client.cookies.set("session", "forged")
    assert client.get("/policies").status_code == 401


def test_invalid_requests_do_not_issue(client):
    login(client)
    headers = {"Idempotency-Key": str(uuid4())}
    for change in [{"end_date": "2026-01-01"}, {"full_term_premium_cents": 1.25},
                   {"full_term_premium_cents": 0}, {"coverage_name": " "}, {"balance_cents": 0}]:
        assert client.post("/policies", json=application() | change, headers=headers).status_code == 422
    assert client.post("/policies", json=application(uuid4()), headers=headers).status_code == 404
    assert client.post("/policies", json=application()).status_code == 422
    assert len(client.get("/policies").json()) == 1


def test_rollback_after_charge_insert(client, database, monkeypatch):
    original = policies.post_premium

    def fail_after_posting(*args):
        original(*args)
        raise RuntimeError("injected failure")

    monkeypatch.setattr(policies, "post_premium", fail_after_posting)
    login(client)
    response = client.post("/policies", json=application(), headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 500 and "injected failure" not in response.text
    with Session(database) as db:
        for model in (Policy, Coverage, PolicyEvent, LedgerEntry):
            assert db.scalar(select(func.count()).select_from(model)) == 1


def test_seed_is_repeatable(database):
    with Session(database) as db, db.begin():
        seed(db)
        assert db.scalar(select(func.count()).select_from(LedgerEntry)) == 1
