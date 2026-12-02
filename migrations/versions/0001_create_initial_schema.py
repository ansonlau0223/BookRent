from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "email",
            sa.String(length=255),
            nullable=False
        ),
        sa.Column(
            "password_hash",
            sa.String(length=255),
            nullable=False
        ),
        sa.Column(
            "role",
            sa.String(length=50),
            nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email")
    )

    op.create_table(
        "books",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "title",
            sa.String(length=255),
            nullable=False
        ),
        sa.Column(
            "author",
            sa.String(length=255),
            nullable=False
        ),
        sa.PrimaryKeyConstraint("id")
    )

    op.create_table(
        "book_copies",
        sa.Column(
            "id",
            sa.String(length=50),
            nullable=False
        ),
        sa.Column(
            "book_id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["book_id"],
            ["books.id"]
        ),
        sa.PrimaryKeyConstraint("id")
    )

    op.create_table(
        "rentals",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "book_id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "book_copy_id",
            sa.String(length=50),
            nullable=False
        ),
        sa.Column(
            "start_date",
            sa.Date(),
            nullable=False
        ),
        sa.Column(
            "due_date",
            sa.Date(),
            nullable=False
        ),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"]
        ),
        sa.ForeignKeyConstraint(
            ["book_id"],
            ["books.id"]
        ),
        sa.ForeignKeyConstraint(
            ["book_copy_id"],
            ["book_copies.id"]
        ),
        sa.PrimaryKeyConstraint("id")
    )

    op.create_table(
        "reservations",
        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "book_id",
            sa.Integer(),
            nullable=False
        ),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"]
        ),
        sa.ForeignKeyConstraint(
            ["book_id"],
            ["books.id"]
        ),
        sa.PrimaryKeyConstraint("id")
    )


def downgrade() -> None:
    op.drop_table("reservations")
    op.drop_table("rentals")
    op.drop_table("book_copies")
    op.drop_table("books")
    op.drop_table("users")