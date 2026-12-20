"""SQLite persistence for applications, contacts, and timeline events."""

from __future__ import annotations

import sqlite3
import threading
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from jobtracker.domain import (
    Application,
    ApplicationInput,
    Compensation,
    NewEvent,
    NotFoundError,
    TimelineEvent,
    ordered_events,
    utcnow,
)
from jobtracker.migrations import apply_migrations, connect, schema_version

_COMPENSATION_COLUMNS = (
    "compensation_min",
    "compensation_max",
    "compensation_currency",
    "compensation_period",
    "compensation_raw",
)


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = connect(self.path)
        self._lock = threading.Lock()
        apply_migrations(self.conn)

    def close(self) -> None:
        self.conn.close()

    def schema_version(self) -> int:
        with self._lock:
            return schema_version(self.conn)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
            else:
                self.conn.execute("COMMIT")

    def list_applications(
        self,
        *,
        query: str = "",
        chances: str | None = None,
        source: str | None = None,
    ) -> list[Application]:
        clauses: list[str] = []
        params: list[object] = []
        if query:
            like = f"%{_escape_like(query.casefold())}%"
            clauses.append(
                """
                (
                    lower(coalesce(companies.name, '')) LIKE ? ESCAPE '\\'
                    OR lower(applications.title) LIKE ? ESCAPE '\\'
                    OR lower(applications.notes) LIKE ? ESCAPE '\\'
                    OR lower(coalesce(applications.source, '')) LIKE ? ESCAPE '\\'
                    OR lower(coalesce(applications.employment_type, '')) LIKE ? ESCAPE '\\'
                    OR EXISTS (
                        SELECT 1
                        FROM application_contacts
                        JOIN contacts ON contacts.id = application_contacts.contact_id
                        WHERE application_contacts.application_id = applications.id
                          AND lower(contacts.name) LIKE ? ESCAPE '\\'
                    )
                )
                """
            )
            params.extend([like] * 6)
        if chances == "unset":
            clauses.append("applications.chances IS NULL")
        elif chances:
            clauses.append("applications.chances = ?")
            params.append(chances)
        if source:
            clauses.append("applications.source = ?")
            params.append(source)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT applications.*, companies.name AS company_name
            FROM applications
            LEFT JOIN companies ON companies.id = applications.company_id
            {where}
            ORDER BY applications.id
        """
        with self._lock:
            rows = self.conn.execute(sql, params).fetchall()
            return _hydrate_many(self.conn, rows)

    def get_application(self, application_id: int) -> Application:
        with self._lock:
            return self._get(self.conn, application_id)

    def has_import_key(self, import_key: str) -> bool:
        with self._lock:
            row = self.conn.execute(
                "SELECT 1 FROM applications WHERE import_key = ?",
                (import_key,),
            ).fetchone()
            return row is not None

    def insert_application(
        self,
        data: ApplicationInput,
        events: list[NewEvent],
    ) -> Application:
        with self.transaction() as connection:
            now = utcnow()
            compensation = data.compensation
            cursor = connection.execute(
                """
                INSERT INTO applications (
                    company_id, title, employment_type, source, chances, notes,
                    compensation_min, compensation_max, compensation_currency,
                    compensation_period, compensation_raw, import_key, favorite,
                    created_at, updated_at
                )
                VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.title,
                    data.employment_type,
                    data.source,
                    data.chances,
                    data.notes,
                    None if compensation is None else compensation.minimum,
                    None if compensation is None else compensation.maximum,
                    None if compensation is None else compensation.currency,
                    None if compensation is None else compensation.period,
                    None if compensation is None else compensation.raw,
                    data.import_key,
                    1 if data.favorite else 0,
                    now,
                    now,
                ),
            )
            application_id = int(cursor.lastrowid)
            _set_company(connection, application_id, data.company_name)
            _set_recruiter(connection, application_id, data.recruiter_name)
            for event in events:
                _insert_event(connection, application_id, event, now)
            _cleanup(connection)
            return self._get(connection, application_id)

    def update_application(self, application_id: int, data: ApplicationInput) -> Application:
        with self.transaction() as connection:
            self._require(connection, application_id)
            compensation = data.compensation
            connection.execute(
                """
                UPDATE applications
                SET title = ?,
                    employment_type = ?,
                    source = ?,
                    chances = ?,
                    notes = ?,
                    compensation_min = ?,
                    compensation_max = ?,
                    compensation_currency = ?,
                    compensation_period = ?,
                    compensation_raw = ?,
                    favorite = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    data.title,
                    data.employment_type,
                    data.source,
                    data.chances,
                    data.notes,
                    None if compensation is None else compensation.minimum,
                    None if compensation is None else compensation.maximum,
                    None if compensation is None else compensation.currency,
                    None if compensation is None else compensation.period,
                    None if compensation is None else compensation.raw,
                    1 if data.favorite else 0,
                    utcnow(),
                    application_id,
                ),
            )
            _set_company(connection, application_id, data.company_name)
            _set_recruiter(connection, application_id, data.recruiter_name)
            _cleanup(connection)
            return self._get(connection, application_id)

    def delete_application(self, application_id: int) -> None:
        with self.transaction() as connection:
            self._require(connection, application_id)
            connection.execute("DELETE FROM applications WHERE id = ?", (application_id,))
            _cleanup(connection)

    def insert_event(self, application_id: int, event: NewEvent) -> Application:
        with self.transaction() as connection:
            self._require(connection, application_id)
            now = utcnow()
            _insert_event(connection, application_id, event, now)
            connection.execute(
                "UPDATE applications SET updated_at = ? WHERE id = ?",
                (now, application_id),
            )
            return self._get(connection, application_id)

    def update_event(
        self,
        event_id: int,
        event: NewEvent,
    ) -> Application:
        with self.transaction() as connection:
            row = connection.execute(
                "SELECT application_id FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if row is None:
                raise NotFoundError("Event not found.")
            application_id = int(row["application_id"])
            now = utcnow()
            connection.execute(
                """
                UPDATE events
                SET event_type = ?, occurred_on = ?, notes = ?
                WHERE id = ?
                """,
                (event.event_type, event.occurred_on, event.notes, event_id),
            )
            connection.execute(
                "UPDATE applications SET updated_at = ? WHERE id = ?",
                (now, application_id),
            )
            return self._get(connection, application_id)

    def delete_event(self, event_id: int) -> Application:
        with self.transaction() as connection:
            row = connection.execute(
                "SELECT application_id FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if row is None:
                raise NotFoundError("Event not found.")
            application_id = int(row["application_id"])
            connection.execute("DELETE FROM events WHERE id = ?", (event_id,))
            connection.execute(
                "UPDATE applications SET updated_at = ? WHERE id = ?",
                (utcnow(), application_id),
            )
            return self._get(connection, application_id)

    def _get(self, connection: sqlite3.Connection, application_id: int) -> Application:
        row = connection.execute(
            """
            SELECT applications.*, companies.name AS company_name
            FROM applications
            LEFT JOIN companies ON companies.id = applications.company_id
            WHERE applications.id = ?
            """,
            (application_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError("Application not found.")
        return _hydrate_many(connection, [row])[0]

    def _require(self, connection: sqlite3.Connection, application_id: int) -> None:
        row = connection.execute(
            "SELECT 1 FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError("Application not found.")


def _hydrate_many(
    connection: sqlite3.Connection,
    rows: list[sqlite3.Row],
) -> list[Application]:
    if not rows:
        return []
    ids = [int(row["id"]) for row in rows]
    placeholders = ",".join("?" for _ in ids)
    events_by: dict[int, list[TimelineEvent]] = defaultdict(list)
    for event_row in connection.execute(
        f"""
        SELECT id, application_id, event_type, occurred_on, notes
        FROM events
        WHERE application_id IN ({placeholders})
        """,
        ids,
    ):
        events_by[int(event_row["application_id"])].append(
            TimelineEvent(
                id=int(event_row["id"]),
                event_type=event_row["event_type"],
                occurred_on=event_row["occurred_on"],
                notes=event_row["notes"],
            )
        )
    recruiters: dict[int, str] = {}
    for contact_row in connection.execute(
        f"""
        SELECT application_contacts.application_id AS application_id, contacts.name AS name
        FROM application_contacts
        JOIN contacts ON contacts.id = application_contacts.contact_id
        WHERE application_contacts.role = 'recruiter'
          AND application_contacts.application_id IN ({placeholders})
        ORDER BY contacts.id
        """,
        ids,
    ):
        recruiters.setdefault(int(contact_row["application_id"]), contact_row["name"])

    applications: list[Application] = []
    for row in rows:
        application_id = int(row["id"])
        applications.append(
            Application(
                id=application_id,
                company_name=row["company_name"],
                title=row["title"],
                employment_type=row["employment_type"],
                source=row["source"],
                recruiter_name=recruiters.get(application_id),
                compensation=_compensation_from_row(row),
                chances=row["chances"],
                notes=row["notes"],
                favorite=bool(row["favorite"]),
                events=ordered_events(events_by.get(application_id, [])),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
        )
    return applications


def _compensation_from_row(row: sqlite3.Row) -> Compensation | None:
    if not any(row[column] for column in _COMPENSATION_COLUMNS):
        return None
    return Compensation(
        minimum=row["compensation_min"],
        maximum=row["compensation_max"],
        currency=row["compensation_currency"],
        period=row["compensation_period"],
        raw=row["compensation_raw"],
    )


def _set_company(
    connection: sqlite3.Connection,
    application_id: int,
    name: str | None,
) -> None:
    company_id = None
    if name:
        existing = connection.execute(
            "SELECT id FROM companies WHERE name = ? COLLATE NOCASE",
            (name,),
        ).fetchone()
        if existing is None:
            cursor = connection.execute(
                "INSERT INTO companies(name, created_at) VALUES (?, ?)",
                (name, utcnow()),
            )
            company_id = int(cursor.lastrowid)
        else:
            company_id = int(existing["id"])
    connection.execute(
        "UPDATE applications SET company_id = ? WHERE id = ?",
        (company_id, application_id),
    )


def _set_recruiter(
    connection: sqlite3.Connection,
    application_id: int,
    name: str | None,
) -> None:
    connection.execute(
        """
        DELETE FROM application_contacts
        WHERE application_id = ? AND role = 'recruiter'
        """,
        (application_id,),
    )
    if not name:
        return
    existing = connection.execute(
        "SELECT id FROM contacts WHERE name = ? COLLATE NOCASE",
        (name,),
    ).fetchone()
    if existing is None:
        cursor = connection.execute(
            "INSERT INTO contacts(name, created_at) VALUES (?, ?)",
            (name, utcnow()),
        )
        contact_id = int(cursor.lastrowid)
    else:
        contact_id = int(existing["id"])
    connection.execute(
        """
        INSERT INTO application_contacts(application_id, contact_id, role)
        VALUES (?, ?, 'recruiter')
        """,
        (application_id, contact_id),
    )


def _insert_event(
    connection: sqlite3.Connection,
    application_id: int,
    event: NewEvent,
    now: str,
) -> None:
    connection.execute(
        """
        INSERT INTO events(application_id, event_type, occurred_on, notes, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (application_id, event.event_type, event.occurred_on, event.notes, now),
    )


def _cleanup(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        DELETE FROM companies
        WHERE NOT EXISTS (
            SELECT 1 FROM applications WHERE applications.company_id = companies.id
        )
        """
    )
    connection.execute(
        """
        DELETE FROM contacts
        WHERE NOT EXISTS (
            SELECT 1 FROM application_contacts
            WHERE application_contacts.contact_id = contacts.id
        )
        """
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
