"""Store rotated QuickBooks grants as ciphertext."""
from alembic import op
import sqlalchemy as sa

revision = "ae21021cf801"
down_revision = "b3c854101d17"


def upgrade():
    op.create_table(
        "quickbooks_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("realm", sa.String(), nullable=False, unique=True),
        sa.Column("encrypted_grant", sa.LargeBinary(), nullable=False),
    )


def downgrade():
    op.drop_table("quickbooks_tokens")
