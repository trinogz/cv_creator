"""Pure recruitment rules: parsing, timeline order, and derived status."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

# Pipeline order. Adding a value also requires a SQLite migration because
# event_type is constrained by the schema.
EVENT_TYPES: tuple[str, ...] = (
    "application_submitted",
    "application_viewed",
    "recruiter_contacted",
    "screening",
    "interview_scheduled",
    "interview_completed",
    "interview_canceled",
    "technical_assessment",
    "offer_received",
    "rejection_received",
    "application_withdrawn",
)

PIPELINE_ORDER = {name: index for index, name in enumerate(EVENT_TYPES)}
STATUS_VALUES = frozenset(EVENT_TYPES) | {"no_status"}
UNANSWERED_AFTER_DAYS = 21
CHANCE_VALUES = frozenset({"low", "low_medium", "medium", "high"})
PERIOD_VALUES = frozenset({"hour", "day", "week", "month", "year"})

# Spreadsheet cells use these words for missing data.
SENTINELS = frozenset({"none", "?", "n/a", "na", "-", "unknown", "null"})

_NULL_COMPANY = frozenset({"", "?", "n/a", "na", "unknown", "none", "null"})
_CHANCE_ALIASES = {
    "low": "low",
    "low/medium": "low_medium",
    "lowmedium": "low_medium",
    "medium": "medium",
    "med": "medium",
    "high": "high",
}
_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
_CURRENCY_CODES = ("USD", "EUR", "GBP", "MXN", "BRL", "CAD", "INR")
_PERIOD_WORDS = (
    ("annually", "year"),
    ("annual", "year"),
    ("yearly", "year"),
    ("monthly", "month"),
    ("weekly", "week"),
    ("hourly", "hour"),
    ("daily", "day"),
    ("year", "year"),
    ("month", "month"),
    ("week", "week"),
    ("hour", "hour"),
    ("day", "day"),
    ("yr", "year"),
    ("mo", "month"),
    ("hr", "hour"),
)
_NUMBER = re.compile(r"(\d+(?:\.\d+)?)(\s*[kK])?")


class DomainError(ValueError):
    """The request breaks a recruitment rule."""


class NotFoundError(DomainError):
    """The record does not exist."""


@dataclass(frozen=True)
class Compensation:
    minimum: str | None
    maximum: str | None
    currency: str | None
    period: str | None
    raw: str | None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "minimum": self.minimum,
            "maximum": self.maximum,
            "currency": self.currency,
            "period": self.period,
            "raw": self.raw,
        }


@dataclass(frozen=True)
class TimelineEvent:
    id: int
    event_type: str
    occurred_on: str
    notes: str

    def to_dict(self) -> dict[str, str | int]:
        return {
            "id": self.id,
            "event_type": self.event_type,
            "occurred_on": self.occurred_on,
            "notes": self.notes,
        }


@dataclass
class Application:
    id: int
    company_name: str | None
    title: str
    employment_type: str | None
    source: str | None
    recruiter_name: str | None
    compensation: Compensation | None
    chances: str | None
    notes: str
    events: list[TimelineEvent]
    created_at: str
    updated_at: str
    favorite: bool = False

    @property
    def status(self) -> str:
        return derive_status(self.events)

    @property
    def anchor_date(self) -> str | None:
        return derive_anchor(self.events)

    def to_dict(self) -> dict:
        applied = [
            event.occurred_on
            for event in self.events
            if event.event_type == "application_submitted"
        ]
        event_dates = [event.occurred_on for event in self.events]
        return {
            "id": self.id,
            "company_name": self.company_name,
            "title": self.title,
            "employment_type": self.employment_type,
            "source": self.source,
            "recruiter_name": self.recruiter_name,
            "compensation": None if self.compensation is None else self.compensation.to_dict(),
            "chances": self.chances,
            "notes": self.notes,
            "favorite": self.favorite,
            "status": self.status,
            "anchor_date": self.anchor_date,
            "applied_on": min(applied) if applied else None,
            "last_event_on": max(event_dates) if event_dates else None,
            "events": [event.to_dict() for event in ordered_events(self.events)],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ApplicationInput:
    company_name: str | None
    title: str
    employment_type: str | None
    source: str | None
    recruiter_name: str | None
    compensation: Compensation | None
    chances: str | None
    notes: str
    import_key: str | None = None
    favorite: bool = False


@dataclass(frozen=True)
class NewEvent:
    event_type: str
    occurred_on: str
    notes: str


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def derive_status(events: list[TimelineEvent]) -> str:
    """Current status is the latest event. Same-day ties follow insertion order."""
    ordered = ordered_events(events)
    if not ordered:
        return "no_status"
    return ordered[-1].event_type


def derive_anchor(events: list[TimelineEvent]) -> str | None:
    """Earliest application date, or the earliest event when nothing was submitted."""
    submitted = [
        event.occurred_on
        for event in events
        if event.event_type == "application_submitted"
    ]
    if submitted:
        return min(submitted)
    if events:
        return min(event.occurred_on for event in events)
    return None


def ordered_events(events: list[TimelineEvent]) -> list[TimelineEvent]:
    return sorted(events, key=lambda event: (event.occurred_on, event.id))


def is_logically_deleted(application: Application) -> bool:
    """A rejection retires the application without removing its row."""
    return application.status == "rejection_received"


def status_on(application: Application) -> str:
    """Date of the current status. Uses the record's creation date when it has no events."""
    return latest_activity(application)[0]


def latest_activity(application: Application) -> tuple[str, int]:
    """Date and id of the latest event, for ordering the list newest first.

    A record with no events uses its creation date. On the same day, the event
    recorded later sorts first.
    """
    ordered = ordered_events(application.events)
    if ordered:
        event = ordered[-1]
        return (event.occurred_on, event.id)
    return (application.created_at[:10], 0)


def is_status_too_old(application: Application, today: date) -> bool:
    """Hide a record once its current status is more than three weeks old.

    A favorite stays visible. The row stays stored either way. Exactly 21 days
    is still shown. A rejection is excluded separately.
    """
    if application.favorite:
        return False
    age = (today - date.fromisoformat(status_on(application))).days
    return age > UNANSWERED_AFTER_DAYS


def parse_favorite(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        return value != 0
    text = str(value).strip().casefold()
    if text in {"", "0", "false", "no", "off"}:
        return False
    if text in {"1", "true", "yes", "on"}:
        return True
    raise DomainError("Favorite must be true or false.")


def require_title(value: object) -> str:
    title = _text(value)
    if title is None:
        raise DomainError("Position is required.")
    if len(title) > 200:
        raise DomainError("Position must be 200 characters or fewer.")
    return title


def clean_company(value: object) -> str | None:
    text = _text(value)
    if text is None or text.casefold() in _NULL_COMPANY:
        return None
    return _limit(text, 200, "Company")


def clean_optional_name(value: object, label: str) -> str | None:
    text = _blank_to_none(value)
    if text is None:
        return None
    return _limit(text, 200, label)


def clean_source(value: object) -> str | None:
    text = _blank_to_none(value)
    if text is None:
        return None
    return _limit(text, 200, "Platform")


def clean_employment(value: object) -> str | None:
    text = _blank_to_none(value)
    if text is None:
        return None
    return _limit(text, 100, "Employment type")


def normalize_notes(value: object, *, limit: int = 20000, label: str = "Notes") -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if len(text) > limit:
        raise DomainError(f"{label} must be {limit} characters or fewer.")
    return text


def parse_date(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.casefold() in SENTINELS:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise DomainError(f"Unrecognized date: {text}")


def parse_chance(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.casefold() in SENTINELS:
        return None
    if text in CHANCE_VALUES:
        return text
    key = text.casefold().replace(" ", "").replace("-", "/")
    canonical = _CHANCE_ALIASES.get(key)
    if canonical is None:
        raise DomainError("Chances must be Low, Low/medium, Medium, or High.")
    return canonical


def parse_event_type(value: object) -> str:
    text = _text(value)
    if text not in EVENT_TYPES:
        raise DomainError("Choose a recruitment event from the timeline list.")
    return text


def parse_compensation(value: object) -> Compensation | None:
    """Parse an optional salary cell.

    Amounts use US-style thousands separators (120,000) and an optional k
    suffix. Unparseable text such as "competitive" is kept as raw text.
    """
    if value is None:
        return None
    raw_text = str(value).strip()
    if raw_text == "" or raw_text.casefold() in SENTINELS:
        return None

    working = raw_text
    currency = None
    for symbol, code in _CURRENCY_SYMBOLS.items():
        if symbol in working:
            currency = code
            working = working.replace(symbol, " ")
    for code in _CURRENCY_CODES:
        match = re.search(rf"\b{code}\b", working, flags=re.IGNORECASE)
        if match:
            currency = code
            working = re.sub(rf"\b{code}\b", " ", working, flags=re.IGNORECASE)

    period = None
    for word, canonical in _PERIOD_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", working, flags=re.IGNORECASE):
            period = canonical
            working = re.sub(rf"\b{re.escape(word)}\b", " ", working, count=1, flags=re.IGNORECASE)
            break

    working = working.replace(",", "")
    numbers: list[Decimal] = []
    suffixes: list[bool] = []
    for match in _NUMBER.finditer(working):
        try:
            number = Decimal(match.group(1))
        except InvalidOperation:
            continue
        has_suffix = bool(match.group(2))
        if has_suffix:
            number *= 1000
        numbers.append(number)
        suffixes.append(has_suffix)

    if not numbers or len(numbers) > 2:
        return Compensation(None, None, currency, period, raw_text)

    # "80-100k" means both ends are in thousands.
    if (
        len(numbers) == 2
        and suffixes[1]
        and not suffixes[0]
        and numbers[0] < 1000
        and numbers[1] >= 1000
    ):
        numbers[0] *= 1000

    minimum = _money(numbers[0])
    maximum = _money(numbers[1]) if len(numbers) > 1 else minimum
    if Decimal(maximum) < Decimal(minimum):
        minimum, maximum = maximum, minimum
    return Compensation(minimum, maximum, currency, period, raw_text)


def _money(number: Decimal) -> str:
    if number == number.to_integral():
        return format(number.quantize(Decimal("1")), "f")
    return format(number.quantize(Decimal("0.01")), "f")


def _blank_to_none(value: object) -> str | None:
    text = _text(value)
    if text is None or text.casefold() in SENTINELS:
        return None
    return text


def _text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _limit(text: str, limit: int, label: str) -> str:
    if len(text) > limit:
        raise DomainError(f"{label} must be {limit} characters or fewer.")
    return text
