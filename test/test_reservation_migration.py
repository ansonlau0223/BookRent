"""Validate the reservation migration against existing rows without a development database."""
import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_reservation_timestamp_migration_preserves_existing_rows():
    path = Path(__file__).resolve().parents[1] / "migrations/versions/e6f28a401bcd_add_reservation_created_at.py"
    spec = importlib.util.spec_from_file_location("reservation_timestamp_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE reservations (id INTEGER PRIMARY KEY, status TEXT)"))
        connection.execute(text("INSERT INTO reservations (id, status) VALUES (1, 'waiting')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        assert "created_at" in {col["name"] for col in inspect(connection).get_columns("reservations")}
        assert connection.execute(text("SELECT id, status, created_at FROM reservations")).one() == (1, "waiting", None)
    engine.dispose()
