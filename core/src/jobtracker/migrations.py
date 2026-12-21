"""SQLite schema migrations.

Each migration runs in its own transaction. Versions are contiguous and start
at 1. SQL text is frozen here so an already-applied migration never changes
under an existing database.
"""

from __future__ import annotations

import sqlite3

from jobtracker.domain import utcnow

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE companies (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE UNIQUE INDEX idx_companies_name ON companies(name COLLATE NOCASE);

        CREATE TABLE contacts (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE UNIQUE INDEX idx_contacts_name ON contacts(name COLLATE NOCASE);

        CREATE TABLE applications (
            id INTEGER PRIMARY KEY,
            company_id INTEGER REFERENCES companies(id),
            title TEXT NOT NULL,
            employment_type TEXT,
            source TEXT,
            chances TEXT CHECK (
                chances IS NULL OR chances IN ('low', 'low_medium', 'medium', 'high')
            ),
            notes TEXT NOT NULL DEFAULT '',
            compensation_min TEXT,
            compensation_max TEXT,
            compensation_currency TEXT,
            compensation_period TEXT CHECK (
                compensation_period IS NULL
                OR compensation_period IN ('hour', 'day', 'week', 'month', 'year')
            ),
            compensation_raw TEXT,
            import_key TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE UNIQUE INDEX idx_applications_import_key ON applications(import_key);
        CREATE INDEX idx_applications_company ON applications(company_id);

        CREATE TABLE application_contacts (
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            contact_id INTEGER NOT NULL REFERENCES contacts(id),
            role TEXT NOT NULL DEFAULT 'recruiter',
            PRIMARY KEY (application_id, contact_id)
        );

        CREATE TABLE events (
            id INTEGER PRIMARY KEY,
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            event_type TEXT NOT NULL CHECK (
                event_type IN (
                    'application_submitted',
                    'recruiter_contacted',
                    'screening',
                    'interview_scheduled',
                    'interview_completed',
                    'interview_canceled',
                    'technical_assessment',
                    'offer_received',
                    'rejection_received',
                    'application_withdrawn'
                )
            ),
            occurred_on TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE INDEX idx_events_application ON events(application_id, occurred_on);
        """,
    ),
    (
        2,
        """
        ALTER TABLE applications ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0;

        UPDATE events
        SET notes = ''
        WHERE event_type = 'recruiter_contacted' AND notes = 'Invitation received';
        """,
    ),
    (
        3,
        """
        CREATE TABLE events_next (
            id INTEGER PRIMARY KEY,
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            event_type TEXT NOT NULL CHECK (
                event_type IN (
                    'application_submitted',
                    'application_viewed',
                    'recruiter_contacted',
                    'screening',
                    'interview_scheduled',
                    'interview_completed',
                    'interview_canceled',
                    'technical_assessment',
                    'offer_received',
                    'rejection_received',
                    'application_withdrawn'
                )
            ),
            occurred_on TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        INSERT INTO events_next(id, application_id, event_type, occurred_on, notes, created_at)
        SELECT id, application_id, event_type, occurred_on, notes, created_at FROM events;

        DROP TABLE events;

        ALTER TABLE events_next RENAME TO events;

        CREATE INDEX idx_events_application ON events(application_id, occurred_on);
        """,
    ),
    (
        4,
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            given_name TEXT NOT NULL DEFAULT '',
            family_name TEXT NOT NULL DEFAULT '',
            email TEXT,
            phone TEXT,
            linkedin TEXT,
            github TEXT,
            address TEXT,
            shared_cv INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        INSERT INTO users (
            id, given_name, family_name, shared_cv, created_at, updated_at
        ) VALUES (1, '', '', 1, datetime('now'), datetime('now'));

        INSERT INTO app_settings(key, value) VALUES ('active_user_id', '1');

        ALTER TABLE applications ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1;

        DROP INDEX idx_applications_import_key;

        CREATE UNIQUE INDEX idx_applications_user_import
            ON applications(user_id, import_key);

        CREATE INDEX idx_applications_user ON applications(user_id);
        """,
    ),
    (
        5,
        """
        CREATE TABLE application_letters (
            application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
            lang TEXT NOT NULL CHECK (lang IN ('en', 'de', 'es', 'pt')),
            PRIMARY KEY (application_id, lang)
        );

        CREATE INDEX idx_application_letters_lang ON application_letters(lang);
        """,
    ),
)


class MigrationError(RuntimeError):
    """The schema could not be migrated."""


def connect(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.isolation_level = None
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def apply_migrations(
    connection: sqlite3.Connection,
    migrations: tuple[tuple[int, str], ...] | list[tuple[int, str]] | None = None,
) -> int:
    steps = tuple(migrations) if migrations is not None else MIGRATIONS
    _validate_versions(steps)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    applied = {
        int(row["version"])
        for row in connection.execute("SELECT version FROM schema_migrations")
    }
    for version, sql in steps:
        if version in applied:
            continue
        expected = (max(applied) if applied else 0) + 1
        if version != expected:
            raise MigrationError(
                f"Refusing to apply migration {version} before migration {expected}."
            )
        try:
            connection.execute("BEGIN IMMEDIATE")
            for statement in _statements(sql):
                connection.execute(statement)
            connection.execute(
                "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (version, utcnow()),
            )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
        applied.add(version)
    return max(applied) if applied else 0


def schema_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT MAX(version) AS version FROM schema_migrations").fetchone()
    if row is None or row["version"] is None:
        return 0
    return int(row["version"])


def _validate_versions(steps: tuple[tuple[int, str], ...]) -> None:
    expected = 1
    for version, _sql in steps:
        if version != expected:
            raise MigrationError(
                f"Migration versions must be contiguous starting at 1, found {version}."
            )
        expected += 1


def _statements(sql: str) -> list[str]:
    return [part.strip() for part in sql.split(";") if part.strip()]
