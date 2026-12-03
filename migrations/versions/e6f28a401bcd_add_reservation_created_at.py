"""Record reservation creation times for new reservations.

Revision ID: e6f28a401bcd
Revises: c72d1f80ab93
"""
from alembic import op
import sqlalchemy as sa

revision = "e6f28a401bcd"
down_revision = "c72d1f80ab93"
branch_labels = None
depends_on = None


def upgrade():
    # Historical creation times are unknown; keep them NULL rather than inventing dates.
    op.add_column("reservations", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("reservations", "created_at")
