"""Issue one unpaid fictional policy. No sandbox transactions are simulated."""
from datetime import date
from uuid import UUID, uuid4
import argparse

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.auth import SUNRISE_ID
from app.database import engine
from app.models import Customer, Policy
from app.schemas import PolicyCreate
from app.services.policies import issue

POLICY_ID = UUID("00000000-0000-4000-8000-000000000002")


def seed(db: Session):
    if db.get(Customer, SUNRISE_ID) is None:
        db.add(Customer(id=SUNRISE_ID, business_name="Sunrise Coffee LLC", email="owner@sunrise.example"))
        db.flush()
    if db.get(Policy, POLICY_ID) is None:
        data = PolicyCreate(customer_id=SUNRISE_ID, coverage_name="General liability",
                            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
                            full_term_premium_cents=365_000)
        issue(db, data, POLICY_ID, "POL-001")


def seed_debrief(db: Session):
    """Reserve a distinct policy for real Checkout. Never insert payment fixtures."""
    db.execute(text("SELECT pg_advisory_xact_lock(720179)"))
    if not db.scalar(select(Policy.id).filter_by(policy_number="DEBRIEF-001")):
        data = PolicyCreate(customer_id=SUNRISE_ID, coverage_name="General liability",
                            start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
                            full_term_premium_cents=365_000)
        issue(db, data, uuid4(), "DEBRIEF-001")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--debrief", action="store_true")
    args = parser.parse_args()
    with Session(engine) as session, session.begin():
        seed(session)
        if args.debrief:
            seed_debrief(session)
