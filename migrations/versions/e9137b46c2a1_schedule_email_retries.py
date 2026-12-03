"""Add the scheduled next attempt time to email outbox jobs."""
from alembic import op
import sqlalchemy as sa

revision = "e9137b46c2a1"
down_revision = "a471c2d81ef0"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "email_outbox",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade():
    op.drop_column("email_outbox", "next_attempt_at")
