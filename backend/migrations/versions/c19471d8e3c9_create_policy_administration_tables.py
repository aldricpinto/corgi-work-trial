"""create policy administration tables

Revision ID: c19471d8e3c9
Revises:
Create Date: 2026-12-15 14:58:48.510066

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c19471d8e3c9'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('customers',
    sa.Column('business_name', sa.String(), nullable=False),
    sa.Column('email', sa.String(), nullable=False),
    sa.Column('stripe_customer_id', sa.String(), nullable=True),
    sa.Column('quickbooks_customer_id', sa.String(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('quickbooks_customer_id'),
    sa.UniqueConstraint('stripe_customer_id')
    )
    op.create_table('policies',
    sa.Column('customer_id', sa.Uuid(), nullable=False),
    sa.Column('policy_number', sa.String(), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('cancelled_effective_date', sa.Date(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('cancelled_effective_date >= start_date AND cancelled_effective_date < end_date', name='valid_cancellation'),
    sa.CheckConstraint('start_date < end_date', name='valid_term'),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('policy_number')
    )
    op.create_index(op.f('ix_policies_customer_id'), 'policies', ['customer_id'], unique=False)
    op.create_table('coverages',
    sa.Column('policy_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('full_term_premium_cents', sa.BigInteger(), nullable=False),
    sa.Column('effective_date', sa.Date(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('full_term_premium_cents > 0', name='positive_premium'),
    sa.ForeignKeyConstraint(['policy_id'], ['policies.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('policy_id', 'id')
    )
    op.create_table('payment_operations',
    sa.Column('policy_id', sa.Uuid(), nullable=False),
    sa.Column('operation_type', sa.String(), nullable=False),
    sa.Column('amount_cents', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(), nullable=False),
    sa.Column('stripe_checkout_session_id', sa.String(), nullable=True),
    sa.Column('stripe_payment_intent_id', sa.String(), nullable=True),
    sa.Column('stripe_refund_id', sa.String(), nullable=True),
    sa.Column('original_payment_id', sa.Uuid(), nullable=True),
    sa.Column('idempotency_key', sa.String(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(operation_type = 'payment' AND original_payment_id IS NULL) OR (operation_type = 'refund' AND original_payment_id IS NOT NULL)", name='operation_kind'),
    sa.CheckConstraint("status IN ('pending','succeeded','failed','expired')", name='operation_status'),
    sa.CheckConstraint('amount_cents > 0', name='positive_operation'),
    sa.ForeignKeyConstraint(['policy_id', 'original_payment_id'], ['payment_operations.policy_id', 'payment_operations.id'], ),
    sa.ForeignKeyConstraint(['policy_id'], ['policies.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('idempotency_key'),
    sa.UniqueConstraint('policy_id', 'id'),
    sa.UniqueConstraint('stripe_checkout_session_id'),
    sa.UniqueConstraint('stripe_refund_id')
    )
    op.create_index('one_operation_per_intent', 'payment_operations', ['stripe_payment_intent_id'], unique=True, postgresql_where=sa.text("operation_type = 'payment'"))
    op.create_table('policy_events',
    sa.Column('policy_id', sa.Uuid(), nullable=False),
    sa.Column('coverage_id', sa.Uuid(), nullable=True),
    sa.Column('event_type', sa.String(), nullable=False),
    sa.Column('effective_date', sa.Date(), nullable=False),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('reason', sa.String(), nullable=True),
    sa.Column('actor', sa.String(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("event_type IN ('issued','endorsed','corrected','cancelled')", name='event_kind'),
    sa.ForeignKeyConstraint(['policy_id', 'coverage_id'], ['coverages.policy_id', 'coverages.id'], ),
    sa.ForeignKeyConstraint(['policy_id'], ['policies.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('policy_id', 'id')
    )
    op.create_index('one_issuance', 'policy_events', ['policy_id'], unique=True, postgresql_where=sa.text("event_type = 'issued'"))
    op.create_table('ledger_entries',
    sa.Column('policy_id', sa.Uuid(), nullable=False),
    sa.Column('coverage_id', sa.Uuid(), nullable=True),
    sa.Column('policy_event_id', sa.Uuid(), nullable=True),
    sa.Column('payment_operation_id', sa.Uuid(), nullable=True),
    sa.Column('original_entry_id', sa.Uuid(), nullable=True),
    sa.Column('entry_type', sa.String(), nullable=False),
    sa.Column('amount_cents', sa.BigInteger(), nullable=False),
    sa.Column('description', sa.String(), nullable=False),
    sa.Column('calculation', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('quickbooks_reference', sa.String(), nullable=True),
    sa.Column('quickbooks_sync_status', sa.String(), server_default='pending', nullable=False),
    sa.Column('posted_sequence', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("\n            (entry_type IN ('premium','endorsement') AND amount_cents > 0)\n            OR (entry_type = 'adjustment' AND original_entry_id IS NOT NULL)\n            OR (entry_type = 'cancellation_credit' AND amount_cents <= 0 AND original_entry_id IS NOT NULL)\n            OR (entry_type = 'payment' AND amount_cents < 0)\n            OR (entry_type = 'refund' AND amount_cents > 0)\n        ", name='signed_amount'),
    sa.CheckConstraint("\n            CASE WHEN entry_type IN ('payment','refund') THEN\n                payment_operation_id IS NOT NULL AND policy_event_id IS NULL\n            ELSE\n                policy_event_id IS NOT NULL AND coverage_id IS NOT NULL AND payment_operation_id IS NULL\n                AND calculation IS NOT NULL AND jsonb_typeof(calculation) = 'object' AND calculation <> '{}'::jsonb\n            END\n        ", name='posting_source'),
    sa.CheckConstraint("quickbooks_sync_status IN ('pending','synced','failed')", name='sync_status'),
    sa.ForeignKeyConstraint(['policy_id', 'coverage_id'], ['coverages.policy_id', 'coverages.id'], ),
    sa.ForeignKeyConstraint(['policy_id', 'original_entry_id'], ['ledger_entries.policy_id', 'ledger_entries.id'], ),
    sa.ForeignKeyConstraint(['policy_id', 'payment_operation_id'], ['payment_operations.policy_id', 'payment_operations.id'], ),
    sa.ForeignKeyConstraint(['policy_id', 'policy_event_id'], ['policy_events.policy_id', 'policy_events.id'], ),
    sa.ForeignKeyConstraint(['policy_id'], ['policies.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('payment_operation_id'),
    sa.UniqueConstraint('policy_event_id', 'coverage_id', name='one_post_per_event_coverage'),
    sa.UniqueConstraint('policy_id', 'id'),
    sa.UniqueConstraint('posted_sequence')
    )
    op.create_index('one_base_charge', 'ledger_entries', ['policy_id'], unique=True, postgresql_where=sa.text("entry_type = 'premium'"))
    op.create_index('one_charge_per_coverage', 'ledger_entries', ['coverage_id'], unique=True, postgresql_where=sa.text("entry_type IN ('premium','endorsement')"))
    op.execute("""
        CREATE FUNCTION protect_posting() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND TG_TABLE_NAME = 'ledger_entries' THEN
                IF (to_jsonb(NEW) - 'quickbooks_reference' - 'quickbooks_sync_status') =
                   (to_jsonb(OLD) - 'quickbooks_reference' - 'quickbooks_sync_status') THEN
                    RETURN NEW;
                END IF;
            END IF;
            RAISE EXCEPTION 'Posted records are immutable' USING ERRCODE = '23514';
        END $$;
    """)
    for table in ("ledger_entries", "policy_events"):
        op.execute(f"CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION protect_posting()")
        op.execute(f"CREATE TRIGGER prevent_truncate BEFORE TRUNCATE ON {table} "
                   "FOR EACH STATEMENT EXECUTE FUNCTION protect_posting()")

    op.execute("""
        CREATE FUNCTION verify_cash_posting() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM 1 FROM payment_operations
            WHERE id = NEW.payment_operation_id AND policy_id = NEW.policy_id
              AND status = 'succeeded' AND operation_type = NEW.entry_type
              AND amount_cents = abs(NEW.amount_cents) FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Cash posting needs a matching settled operation' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER verify_cash BEFORE INSERT ON ledger_entries
        FOR EACH ROW WHEN (NEW.payment_operation_id IS NOT NULL)
        EXECUTE FUNCTION verify_cash_posting()
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('one_charge_per_coverage', table_name='ledger_entries', postgresql_where=sa.text("entry_type IN ('premium','endorsement')"))
    op.drop_index('one_base_charge', table_name='ledger_entries', postgresql_where=sa.text("entry_type = 'premium'"))
    op.drop_table('ledger_entries')
    op.drop_index('one_issuance', table_name='policy_events', postgresql_where=sa.text("event_type = 'issued'"))
    op.drop_table('policy_events')
    op.drop_index('one_operation_per_intent', table_name='payment_operations', postgresql_where=sa.text("operation_type = 'payment'"))
    op.drop_table('payment_operations')
    op.drop_table('coverages')
    op.drop_index(op.f('ix_policies_customer_id'), table_name='policies')
    op.drop_table('policies')
    op.drop_table('customers')
    op.execute("DROP FUNCTION verify_cash_posting()")
    op.execute("DROP FUNCTION protect_posting()")
