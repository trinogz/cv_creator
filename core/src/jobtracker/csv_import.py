"""Import the recruitment spreadsheet without duplicating rows on a second pass."""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

from jobtracker.domain import (
    PIPELINE_ORDER,
    DomainError,
    NewEvent,
    parse_date,
)
from jobtracker.services import Context, _input_from_params

_REQUIRED = ("company", "position")
_DATE_ALIASES = {
    "application_date": ("application_date",),
    "invitation_date": ("invitation_date", "contact_date"),
    "rejected_date": ("rejected_date",),
}


def import_csv(ctx: Context, params: dict) -> dict:
    if params.get("csv_text"):
        text = str(params["csv_text"])
    elif params.get("path"):
        path = Path(str(params["path"]))
        if not path.is_file():
            raise DomainError(f"CSV file not found: {path}")
        text = path.read_text(encoding="utf-8-sig")
    else:
        raise DomainError("Choose a CSV file to import.")
    return import_csv_text(ctx, text)


def import_csv_text(ctx: Context, text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise DomainError("The CSV file has no header row.")
    fields = {(name or "").strip() for name in reader.fieldnames}
    missing = [name for name in _REQUIRED if name not in fields]
    if missing:
        raise DomainError(f"The CSV file is missing columns: {', '.join(missing)}.")
    for canonical, aliases in _DATE_ALIASES.items():
        if not any(alias in fields for alias in aliases):
            raise DomainError(f"The CSV file is missing a {canonical} column.")

    imported = 0
    skipped = 0
    errors: list[dict[str, object]] = []
    for offset, row in enumerate(reader, start=2):
        if _row_empty(row):
            continue
        try:
            created = _import_row(ctx, row)
        except DomainError as exc:
            errors.append({"row": offset, "message": str(exc)})
            continue
        if created:
            imported += 1
        else:
            skipped += 1
    return {
        "imported": imported,
        "skipped": skipped,
        "failed": len(errors),
        "errors": errors[:50],
    }


def _import_row(ctx: Context, row: dict) -> bool:
    normalized = {_header(key): value for key, value in row.items()}
    title = normalized.get("position")
    company = normalized.get("company")
    recruiter = normalized.get("recruiter")
    applied = parse_date(normalized.get("application_date"))
    invitation = parse_date(_first(normalized, _DATE_ALIASES["invitation_date"]))
    rejected = parse_date(normalized.get("rejected_date"))
    key = _fingerprint(company, title, recruiter, applied, invitation, rejected)
    if ctx.db.has_import_key(key):
        return False
    params = {
        "company_name": company,
        "title": title,
        "recruiter_name": recruiter,
        "employment_type": normalized.get("job_type"),
        "source": normalized.get("platform"),
        "compensation_text": normalized.get("salary"),
        "chances": normalized.get("chances"),
        "notes": normalized.get("notes"),
    }
    data = _input_from_params(params, import_key=key)
    events = _events(applied, invitation, rejected)
    ctx.db.insert_application(data, events)
    return True


def _events(
    applied: str | None,
    invitation: str | None,
    rejected: str | None,
) -> list[NewEvent]:
    events: list[NewEvent] = []
    if applied:
        events.append(NewEvent("application_submitted", applied, ""))
    if invitation:
        events.append(NewEvent("recruiter_contacted", invitation, ""))
    if rejected:
        events.append(NewEvent("rejection_received", rejected, ""))
    events.sort(key=lambda event: (event.occurred_on, PIPELINE_ORDER[event.event_type]))
    return events


def _fingerprint(
    company: object,
    title: object,
    recruiter: object,
    applied: str | None,
    invitation: str | None,
    rejected: str | None,
) -> str:
    from jobtracker.domain import clean_company, clean_optional_name, require_title

    company_name = clean_company(company) or ""
    position = require_title(title)
    recruiter_name = clean_optional_name(recruiter, "Recruiter") or ""
    payload = "\n".join(
        [
            company_name.casefold(),
            position.casefold(),
            recruiter_name.casefold(),
            applied or "",
            invitation or "",
            rejected or "",
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _first(row: dict, names: tuple[str, ...]) -> object:
    for name in names:
        if name in row and str(row.get(name) or "").strip():
            return row.get(name)
    for name in names:
        if name in row:
            return row.get(name)
    return None


def _header(name: str | None) -> str:
    return (name or "").strip()


def _row_empty(row: dict) -> bool:
    return all(not str(value or "").strip() for value in row.values())
