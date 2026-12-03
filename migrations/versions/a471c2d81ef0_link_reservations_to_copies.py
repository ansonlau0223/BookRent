"""Link ready reservations to their physical copies.

Legacy ready reservations and reserved copies are paired deterministically within
one book. The old schema contains no evidence of a more specific assignment.
"""
from alembic import op
import sqlalchemy as sa

revision = "a471c2d81ef0"
down_revision = "93a908b5e139"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "reservations",
        sa.Column("book_copy_id", sa.String(50), nullable=True)
    )
    op.create_foreign_key(
        "fk_reservations_book_copy_id", "reservations", "book_copies",
        ["book_copy_id"], ["id"]
    )
    connection = op.get_bind()
    ready = connection.execute(sa.text(
        "SELECT id, book_id FROM reservations WHERE status = 'ready' ORDER BY book_id, id"
    )).all()
    copies = connection.execute(sa.text(
        "SELECT id, book_id FROM book_copies WHERE status = 'reserved' ORDER BY book_id, id"
    )).all()
    ready_by_book = {}
    copies_by_book = {}
    for reservation_id, book_id in ready:
        ready_by_book.setdefault(book_id, []).append(reservation_id)
    for copy_id, book_id in copies:
        copies_by_book.setdefault(book_id, []).append(copy_id)
    if {k: len(v) for k, v in ready_by_book.items()} != {k: len(v) for k, v in copies_by_book.items()}:
        raise RuntimeError("Cannot migrate: ready reservation and reserved copy counts differ for one or more books.")
    for book_id, reservation_ids in ready_by_book.items():
        for reservation_id, copy_id in zip(reservation_ids, copies_by_book[book_id]):
            connection.execute(sa.text(
                "UPDATE reservations SET book_copy_id = :copy_id WHERE id = :reservation_id"
            ), {"copy_id": copy_id, "reservation_id": reservation_id})


def downgrade():
    op.drop_constraint("fk_reservations_book_copy_id", "reservations", type_="foreignkey")
    op.drop_column("reservations", "book_copy_id")
