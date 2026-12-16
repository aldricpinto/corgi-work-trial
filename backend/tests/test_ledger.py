"""PostgreSQL integration checks. Cash operations here are local fixtures only."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import SUNRISE_ID
from app.main import app
from app.models import Coverage, LedgerEntry, PaymentOperation, Policy, PolicyEvent
from seed import POLICY_ID


@pytest.mark.parametrize("mutation", [
    update(LedgerEntry).values(amount_cents=1),
    update(LedgerEntry).values(calculation={"amount_cents": 1}),
    delete(LedgerEntry),
    text("TRUNCATE ledger_entries"),
    update(PolicyEvent).values(actor="someone else"),
])
def test_posted_history_is_immutable(database, mutation):
    with pytest.raises(IntegrityError, match="immutable"), database.begin() as conn:
        conn.execute(mutation)


def test_accounting_metadata_can_change_independently(database):
    with Session(database) as db, db.begin():
        db.execute(update(LedgerEntry).values(quickbooks_sync_status="failed"))
        entry = db.scalar(select(LedgerEntry))
        assert entry.quickbooks_sync_status == "failed"
        assert entry.amount_cents == entry.calculation["amount_cents"] == 365_000


def test_duplicate_premium_and_invalid_amounts_rejected(database):
    with Session(database) as db, db.begin():
        original = db.scalar(select(LedgerEntry))
        for amount in [0, 365_000]:
            with pytest.raises(IntegrityError) as error, db.begin_nested():
                db.add(LedgerEntry(policy_id=POLICY_ID, policy_event_id=original.policy_event_id,
                                   coverage_id=original.coverage_id, entry_type="premium",
                                   description="Duplicate", amount_cents=amount,
                                   calculation=original.calculation))
                db.flush()
            assert error.value.orig.sqlstate == ("23514" if amount == 0 else "23505")
        with pytest.raises(IntegrityError, match="positive_premium"), db.begin_nested():
            db.execute(update(Coverage).values(full_term_premium_cents=-1))
        with pytest.raises(IntegrityError, match="valid_term"), db.begin_nested():
            db.execute(update(Policy).values(end_date=Policy.start_date))


def test_only_matching_successful_operation_can_post_once(database, client):
    client.post("/session", json={"role": "broker"})
    url = f"/policies/{POLICY_ID}"
    with Session(database) as db, db.begin():
        payment = PaymentOperation(policy_id=POLICY_ID, operation_type="payment", amount_cents=100_000,
                                   status="pending", idempotency_key="fixture-1")
        db.add(payment)
        db.flush()

        def post(amount):
            db.add(LedgerEntry(policy_id=POLICY_ID, payment_operation_id=payment.id,
                               entry_type="payment", description="Test payment", amount_cents=amount))
            db.flush()

        for status, amount in [("pending", -100_000), ("failed", -100_000), ("succeeded", -1)]:
            payment.status = status
            db.flush()
            with pytest.raises(IntegrityError, match="matching settled operation"), db.begin_nested():
                post(amount)
        post(-100_000)
        with pytest.raises(IntegrityError) as duplicate, db.begin_nested():
            post(-100_000)
        assert duplicate.value.orig.sqlstate == "23505"

    summary = client.get(url).json()
    assert summary["net_premium_cents"] == 365_000
    assert summary["net_paid_cents"] == 100_000
    assert summary["balance_cents"] == 265_000
    statement = client.get(url + "/statement").json()
    assert statement["balance_cents"] == 265_000
    assert [row["running_balance_cents"] for row in statement["entries"]] == [365_000, 265_000]


def test_concurrent_retries_issue_once(client, database):
    key = str(uuid4())

    def submit(_):
        with TestClient(app) as browser:
            browser.post("/session", json={"role": "broker"})
            return browser.post("/policies", headers={"Idempotency-Key": key}, json={
                "customer_id": str(SUNRISE_ID), "coverage_name": "Liability",
                "start_date": "2026-01-01", "end_date": "2027-01-01", "full_term_premium_cents": 500,
            }).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [201, 409]
    with Session(database) as db:
        assert db.scalar(select(func.sum(LedgerEntry.amount_cents))) == 365_500


def test_migration_round_trip(database):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    from app.models import Base

    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    with database.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "base")
        assert inspect(conn).get_table_names() == ["alembic_version"]
        command.upgrade(config, "head")
        assert set(inspect(conn).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
