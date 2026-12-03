"""Track physical rental pickup.

Revision ID: f23d49ac7710
Revises: e6f28a401bcd
"""
from alembic import op
import sqlalchemy as sa

revision = 'f23d49ac7710'
down_revision = 'e6f28a401bcd'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('rentals', sa.Column('pickup_status', sa.String(30), nullable=True))
    op.execute("UPDATE rentals SET pickup_status = 'picked_up' WHERE pickup_status IS NULL")
    with op.batch_alter_table('rentals') as batch:
        batch.alter_column('pickup_status', existing_type=sa.String(30), nullable=False, server_default='awaiting_pickup')


def downgrade():
    with op.batch_alter_table('rentals') as batch:
        batch.drop_column('pickup_status')
