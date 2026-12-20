from datetime import date

import pytest

from jobtracker.domain import (
    Application,
    DomainError,
    TimelineEvent,
    derive_anchor,
    derive_status,
    is_status_too_old,
    parse_chance,
    parse_compensation,
    parse_date,
)


def test_dates_use_the_spreadsheet_day_first_format():
    assert parse_date("18/08/2025") == "2025-08-18"
    assert parse_date("31/08/2026") == "2026-08-31"
    assert parse_date("2025-08-18") == "2025-08-18"
    assert parse_date("") is None
    assert parse_date("None") is None
    with pytest.raises(DomainError):
        parse_date("32/08/2025")
    assert date.fromisoformat(parse_date("04/09/2026"))


def test_chances_accept_spreadsheet_labels_and_stored_values():
    assert parse_chance("Low") == "low"
    assert parse_chance("Low/medium") == "low_medium"
    assert parse_chance("Low / medium") == "low_medium"
    assert parse_chance("medium") == "medium"
    assert parse_chance("High") == "high"
    assert parse_chance("low_medium") == "low_medium"
    assert parse_chance("") is None
    assert parse_chance("None") is None
    with pytest.raises(DomainError):
        parse_chance("certain")


def test_compensation_parser():
    assert parse_compensation("?") is None
    assert parse_compensation("None") is None
    assert parse_compensation("") is None

    salary = parse_compensation("80-100k EUR/year")
    assert salary is not None
    assert (salary.minimum, salary.maximum, salary.currency, salary.period) == (
        "80000",
        "100000",
        "EUR",
        "year",
    )

    single = parse_compensation("$120,000 / year")
    assert single is not None
    assert (single.minimum, single.maximum, single.currency, single.period) == (
        "120000",
        "120000",
        "USD",
        "year",
    )

    raw_only = parse_compensation("competitive")
    assert raw_only is not None
    assert raw_only.minimum is None
    assert raw_only.raw == "competitive"


def test_latest_event_is_the_status_and_history_is_kept():
    events = [
        TimelineEvent(1, "application_submitted", "2025-08-18", ""),
        TimelineEvent(2, "rejection_received", "2025-08-18", ""),
    ]
    assert derive_status(events) == "rejection_received"
    assert derive_anchor(events) == "2025-08-18"

    contacted_later = events + [
        TimelineEvent(3, "recruiter_contacted", "2025-08-24", "Invitation received")
    ]
    assert derive_status(contacted_later) == "recruiter_contacted"
    assert len(contacted_later) == 3


def _application(events: list[TimelineEvent], created_on: str = "2026-11-03") -> Application:
    return Application(
        id=1,
        company_name="Acme",
        title="Engineer",
        employment_type=None,
        source=None,
        recruiter_name=None,
        compensation=None,
        chances=None,
        notes="",
        events=events,
        created_at=f"{created_on}T00:00:00Z",
        updated_at=f"{created_on}T00:00:00Z",
    )


def test_any_status_drops_off_after_three_weeks_unless_favorited():
    today = date(2026, 11, 3)
    waiting = _application([TimelineEvent(1, "application_submitted", "2026-10-01", "")])
    still_recent = _application([TimelineEvent(1, "application_submitted", "2026-10-13", "")])
    invited = _application([TimelineEvent(1, "recruiter_contacted", "2026-08-28", "")])
    screened_recently = _application(
        [
            TimelineEvent(1, "application_submitted", "2026-08-01", ""),
            TimelineEvent(2, "screening", "2026-10-20", ""),
        ]
    )
    kept = _application([TimelineEvent(1, "recruiter_contacted", "2026-08-28", "")])
    kept.favorite = True
    undated = _application([], created_on="2026-11-03")
    assert is_status_too_old(waiting, today)
    assert not is_status_too_old(still_recent, today)
    assert is_status_too_old(invited, today)
    assert not is_status_too_old(screened_recently, today)
    assert not is_status_too_old(kept, today)
    assert not is_status_too_old(undated, today)


def test_missing_events_have_no_status():
    assert derive_status([]) == "no_status"
    assert derive_anchor([]) is None
    invitation_only = [TimelineEvent(1, "recruiter_contacted", "2025-08-24", "")]
    assert derive_anchor(invitation_only) == "2025-08-24"
    assert derive_status(invitation_only) == "recruiter_contacted"
