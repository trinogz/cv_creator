import sqlite3

import pytest

from jobtracker.migrations import MigrationError, apply_migrations, connect, schema_version
from jobtracker.repository import Database


def test_fresh_database_migrates_once_and_reopens(tmp_path):
    path = tmp_path / "applications.db"
    database = Database(path)
    assert database.schema_version() == 5
    tables = {
        row[0]
        for row in database.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    assert {
        "companies",
        "contacts",
        "applications",
        "application_contacts",
        "events",
        "application_letters",
        "schema_migrations",
    } <= tables
    database.conn.execute(
        """
        INSERT INTO companies(name, created_at) VALUES ('Google', '2026-01-01T00:00:00Z')
        """
    )
    database.close()

    reopened = Database(path)
    assert reopened.schema_version() == 5
    name = reopened.conn.execute("SELECT name FROM companies").fetchone()["name"]
    assert name == "Google"
    reopened.close()


def test_failed_migration_does_not_advance_the_version(tmp_path):
    connection = connect(str(tmp_path / "partial.db"))
    apply_migrations(connection, [(1, "CREATE TABLE widgets (id INTEGER PRIMARY KEY)")])
    assert schema_version(connection) == 1
    with pytest.raises(sqlite3.OperationalError):
        apply_migrations(
            connection,
            [
                (1, "CREATE TABLE widgets (id INTEGER PRIMARY KEY)"),
                (2, "THIS IS NOT SQL"),
            ],
        )
    assert schema_version(connection) == 1
    still_there = connection.execute(
        "SELECT name FROM sqlite_master WHERE name = 'widgets'"
    ).fetchone()
    assert still_there is not None
    connection.close()


def test_versions_must_be_contiguous():
    connection = connect(":memory:")
    with pytest.raises(MigrationError):
        apply_migrations(connection, [(2, "CREATE TABLE skipped (id INTEGER PRIMARY KEY)")])
    connection.close()
