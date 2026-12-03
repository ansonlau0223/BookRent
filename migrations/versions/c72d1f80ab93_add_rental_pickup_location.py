"""Add an optional rental pickup location."""
from alembic import op
import sqlalchemy as sa

revision = "c72d1f80ab93"
down_revision = "e9137b46c2a1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("rentals", sa.Column("pickup_location", sa.String(200), nullable=True))


def downgrade():
    op.drop_column("rentals", "pickup_location")
