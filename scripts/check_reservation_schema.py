"""Read-only check that the configured database is ready for reservation queries.

Run after `python -m alembic upgrade head` from the project root.
"""
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models.reservation import Reservation
from app.models.user import User
from app.services.reservation_service import get_user_reservations
from app.services.user_service import get_user_profile


def main():
    expected = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
    with engine.connect() as connection:
        actual = set(MigrationContext.configure(connection).get_current_heads())
        if actual != expected:
            raise RuntimeError(f"Database revisions {sorted(actual)} do not match heads {sorted(expected)}; run python -m alembic upgrade head")
        columns = {column["name"] for column in inspect(connection).get_columns("reservations")}
        if "created_at" not in columns:
            raise RuntimeError("reservations.created_at is missing")
        with Session(bind=connection) as db:
            db.execute(select(Reservation).limit(1)).first()
            for user_id in db.scalars(select(User.id)):
                get_user_profile(db, user_id)
                get_user_reservations(db, user_id)
    print("Database migration heads and reservation/profile queries verified.")


if __name__ == "__main__":
    main()
