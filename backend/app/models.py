from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Identity, Index, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Customer(Base):
    __tablename__ = "customers"

    business_name: Mapped[str]
    email: Mapped[str]
    stripe_customer_id: Mapped[str | None] = mapped_column(unique=True)
    quickbooks_customer_id: Mapped[str | None] = mapped_column(unique=True)


class Policy(Base):
    __tablename__ = "policies"
    __table_args__ = (
        CheckConstraint("start_date < end_date", name="valid_term"),
        CheckConstraint("cancelled_effective_date >= start_date AND cancelled_effective_date < end_date",
                        name="valid_cancellation"),
    )

    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    policy_number: Mapped[str] = mapped_column(unique=True)
    start_date: Mapped[date]
    end_date: Mapped[date]
    cancelled_effective_date: Mapped[date | None]


class Coverage(Base):
    __tablename__ = "coverages"
    __table_args__ = (
        UniqueConstraint("policy_id", "id"),
        CheckConstraint("full_term_premium_cents > 0", name="positive_premium"),
    )

    policy_id: Mapped[UUID] = mapped_column(ForeignKey("policies.id"))
    name: Mapped[str]
    full_term_premium_cents: Mapped[int] = mapped_column(BigInteger)
    effective_date: Mapped[date]


class PolicyEvent(Base):
    __tablename__ = "policy_events"
    __table_args__ = (
        UniqueConstraint("policy_id", "id"),
        ForeignKeyConstraint(["policy_id", "coverage_id"], ["coverages.policy_id", "coverages.id"]),
        CheckConstraint("event_type IN ('issued','endorsed','corrected','cancelled')", name="event_kind"),
        Index("one_issuance", "policy_id", unique=True, postgresql_where=text("event_type = 'issued'")),
    )

    policy_id: Mapped[UUID] = mapped_column(ForeignKey("policies.id"))
    coverage_id: Mapped[UUID | None]
    event_type: Mapped[str]
    effective_date: Mapped[date]
    details: Mapped[dict] = mapped_column(JSONB)
    reason: Mapped[str | None]
    actor: Mapped[str]


class PaymentOperation(Base):
    __tablename__ = "payment_operations"
    __table_args__ = (
        UniqueConstraint("policy_id", "id"),
        ForeignKeyConstraint(["policy_id", "original_payment_id"],
                             ["payment_operations.policy_id", "payment_operations.id"]),
        ForeignKeyConstraint(["policy_id", "retry_of_id"],
                             ["payment_operations.policy_id", "payment_operations.id"], name="retry_source"),
        CheckConstraint("amount_cents > 0", name="positive_operation"),
        CheckConstraint("(operation_type = 'payment' AND original_payment_id IS NULL) OR "
                        "(operation_type = 'refund' AND original_payment_id IS NOT NULL)", name="operation_kind"),
        CheckConstraint("status IN ('pending','succeeded','failed','expired','cancelled')", name="operation_status"),
        Index("one_pending_checkout", "policy_id", unique=True,
              postgresql_where=text("operation_type = 'payment' AND status = 'pending'")),
        Index("one_operation_per_intent", "stripe_payment_intent_id", unique=True,
              postgresql_where=text("operation_type = 'payment'")),
    )

    policy_id: Mapped[UUID] = mapped_column(ForeignKey("policies.id"))
    operation_type: Mapped[str]
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str]
    failed_attempts: Mapped[list] = mapped_column(JSONB, server_default="[]")
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(unique=True)
    stripe_payment_intent_id: Mapped[str | None]
    stripe_refund_id: Mapped[str | None] = mapped_column(unique=True)
    original_payment_id: Mapped[UUID | None]
    retry_of_id: Mapped[UUID | None] = mapped_column(unique=True)
    failure_reason: Mapped[str | None]
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        UniqueConstraint("policy_id", "id"),
        ForeignKeyConstraint(["policy_id", "coverage_id"], ["coverages.policy_id", "coverages.id"]),
        ForeignKeyConstraint(["policy_id", "policy_event_id"], ["policy_events.policy_id", "policy_events.id"]),
        ForeignKeyConstraint(["policy_id", "payment_operation_id"],
                             ["payment_operations.policy_id", "payment_operations.id"]),
        ForeignKeyConstraint(["policy_id", "original_entry_id"], ["ledger_entries.policy_id", "ledger_entries.id"]),
        UniqueConstraint("policy_event_id", "coverage_id", name="one_post_per_event_coverage"),
        Index("one_refund_reversal", "original_entry_id", unique=True,
              postgresql_where=text("entry_type = 'refund_reversal'")),
        Index("one_base_charge", "policy_id", unique=True, postgresql_where=text("entry_type = 'premium'")),
        Index("one_charge_per_coverage", "coverage_id", unique=True,
              postgresql_where=text("entry_type IN ('premium','endorsement')")),
        CheckConstraint("""
            (entry_type IN ('premium','endorsement') AND amount_cents > 0)
            OR (entry_type = 'adjustment' AND original_entry_id IS NOT NULL)
            OR (entry_type = 'cancellation_credit' AND amount_cents <= 0 AND original_entry_id IS NOT NULL)
            OR (entry_type = 'payment' AND amount_cents < 0)
            OR (entry_type = 'refund' AND amount_cents > 0)
            OR (entry_type = 'refund_reversal' AND amount_cents < 0 AND original_entry_id IS NOT NULL)
        """, name="signed_amount"),
        CheckConstraint("""
            CASE WHEN entry_type = 'refund_reversal' THEN
                payment_operation_id IS NULL AND policy_event_id IS NULL
            WHEN entry_type IN ('payment','refund') THEN
                payment_operation_id IS NOT NULL AND policy_event_id IS NULL
            ELSE
                policy_event_id IS NOT NULL AND coverage_id IS NOT NULL AND payment_operation_id IS NULL
                AND calculation IS NOT NULL AND jsonb_typeof(calculation) = 'object' AND calculation <> '{}'::jsonb
            END
        """, name="posting_source"),
        CheckConstraint("quickbooks_sync_status IN ('pending','synced','failed')", name="sync_status"),
    )

    policy_id: Mapped[UUID] = mapped_column(ForeignKey("policies.id"))
    coverage_id: Mapped[UUID | None]
    policy_event_id: Mapped[UUID | None]
    payment_operation_id: Mapped[UUID | None] = mapped_column(unique=True)
    original_entry_id: Mapped[UUID | None]
    entry_type: Mapped[str]
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str]
    calculation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    quickbooks_reference: Mapped[str | None]
    quickbooks_sync_status: Mapped[str] = mapped_column(server_default="pending")
    posted_sequence: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)


class QuickBooksToken(Base):
    """One encrypted OAuth grant per sandbox, separate from business records."""
    __tablename__ = "quickbooks_tokens"

    realm: Mapped[str] = mapped_column(unique=True)
    encrypted_grant: Mapped[bytes]
