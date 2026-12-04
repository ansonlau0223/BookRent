"""Add email verification while preserving existing accounts.

Revision ID: a8c713e5d942
Revises: f23d49ac7710
"""
from alembic import op
import sqlalchemy as sa

revision = "a8c713e5d942"
down_revision = "f23d49ac7710"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("users", sa.Column("email_verification_token_hash", sa.String(64), nullable=True))
    op.add_column("users", sa.Column("email_verification_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_verification_token_hash", "users", ["email_verification_token_hash"], unique=True)
    with op.batch_alter_table("users") as batch:
        batch.alter_column("email_verified", server_default=sa.false(), existing_type=sa.Boolean(), nullable=False)


def downgrade():
    op.drop_index("ix_users_verification_token_hash", table_name="users")
    op.drop_column("users", "email_verification_expires_at")
    op.drop_column("users", "email_verification_token_hash")
    op.drop_column("users", "email_verified")
