"""Reserve one checkout per policy and retain declined attempts."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "52d1ab382f60"
down_revision = "c19471d8e3c9"


def upgrade():
    op.add_column("payment_operations", sa.Column("failed_attempts", JSONB, nullable=False, server_default="[]"))
    op.create_index("one_pending_checkout", "payment_operations", ["policy_id"], unique=True,
                    postgresql_where=sa.text("operation_type = 'payment' AND status = 'pending'"))
    op.drop_constraint("operation_status", "payment_operations")
    op.create_check_constraint("operation_status", "payment_operations",
                               "status IN ('pending','succeeded','failed','expired','cancelled')")


def downgrade():
    op.drop_constraint("operation_status", "payment_operations")
    op.execute("UPDATE payment_operations SET status='expired' WHERE status='cancelled'")
    op.create_check_constraint("operation_status", "payment_operations",
                               "status IN ('pending','succeeded','failed','expired')")
    op.drop_index("one_pending_checkout", table_name="payment_operations")
    op.drop_column("payment_operations", "failed_attempts")
