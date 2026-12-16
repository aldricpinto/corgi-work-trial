"""Link retries and allow append-only reversals of late refund failures."""
from alembic import op
import sqlalchemy as sa

revision = "b3c854101d17"
down_revision = "52d1ab382f60"


def ledger_checks(reversals):
    op.drop_constraint("signed_amount", "ledger_entries")
    op.drop_constraint("posting_source", "ledger_entries")
    op.create_check_constraint("signed_amount", "ledger_entries", """
        (entry_type IN ('premium','endorsement') AND amount_cents > 0)
        OR (entry_type = 'adjustment' AND original_entry_id IS NOT NULL)
        OR (entry_type = 'cancellation_credit' AND amount_cents <= 0 AND original_entry_id IS NOT NULL)
        OR (entry_type = 'payment' AND amount_cents < 0)
        OR (entry_type = 'refund' AND amount_cents > 0)
    """ + (" OR (entry_type = 'refund_reversal' AND amount_cents < 0 AND original_entry_id IS NOT NULL)"
           if reversals else ""))
    reversal = ("WHEN entry_type = 'refund_reversal' THEN payment_operation_id IS NULL AND policy_event_id IS NULL"
                if reversals else "")
    op.create_check_constraint("posting_source", "ledger_entries", f"""
        CASE {reversal}
        WHEN entry_type IN ('payment','refund') THEN
            payment_operation_id IS NOT NULL AND policy_event_id IS NULL
        ELSE
            policy_event_id IS NOT NULL AND coverage_id IS NOT NULL AND payment_operation_id IS NULL
            AND calculation IS NOT NULL AND jsonb_typeof(calculation) = 'object' AND calculation <> '{{}}'::jsonb
        END
    """)


def upgrade():
    op.add_column("payment_operations", sa.Column("retry_of_id", sa.Uuid()))
    op.add_column("payment_operations", sa.Column("failure_reason", sa.String()))
    op.create_unique_constraint("one_retry", "payment_operations", ["retry_of_id"])
    op.create_foreign_key("retry_source", "payment_operations", "payment_operations",
                          ["policy_id", "retry_of_id"], ["policy_id", "id"])
    ledger_checks(True)
    op.create_index("one_refund_reversal", "ledger_entries", ["original_entry_id"], unique=True,
                    postgresql_where=sa.text("entry_type = 'refund_reversal'"))


def downgrade():
    op.drop_index("one_refund_reversal", table_name="ledger_entries")
    ledger_checks(False)
    op.drop_constraint("retry_source", "payment_operations")
    op.drop_constraint("one_retry", "payment_operations")
    op.drop_column("payment_operations", "failure_reason")
    op.drop_column("payment_operations", "retry_of_id")
