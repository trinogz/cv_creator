from datetime import date, timedelta

import pytest

from jobtracker.domain import EVENT_TYPES, DomainError, NotFoundError
from jobtracker.repository import Database
from jobtracker.services import (
    Context,
    delete_application,
    get_application,
    list_applications,
    save_application,
    save_event,
    summary,
)


@pytest.fixture
def ctx(tmp_path):
    database = Database(tmp_path / "applications.db")
    context = Context(database)
    yield context
    database.close()


def test_application_without_events_is_a_valid_historical_record(ctx):
    created = save_application(
        ctx,
        {"title": "Data Engineer", "company_name": "?", "notes": "Waiting on a link"},
    )
    assert created["company_name"] is None
    assert created["status"] == "no_status"
    assert created["events"] == []
    assert created["notes"] == "Waiting on a link"


def test_timeline_keeps_history_when_status_changes(ctx):
    created = save_application(
        ctx,
        {
            "title": "Backend Engineer",
            "company_name": "LTK",
            "applied_on": "18/08/2025",
        },
    )
    updated = save_event(
        ctx,
        {
            "application_id": created["id"],
            "event_type": "interview_completed",
            "occurred_on": "2025-08-20",
            "notes": "",
        },
    )
    assert updated["status"] == "interview_completed"
    assert [event["event_type"] for event in updated["events"]] == [
        "application_submitted",
        "interview_completed",
    ]

    reopened = save_event(
        ctx,
        {
            "application_id": created["id"],
            "event_type": "recruiter_contacted",
            "occurred_on": "2025-08-24",
            "notes": "They reopened the role",
        },
    )
    assert reopened["status"] == "recruiter_contacted"
    assert len(reopened["events"]) == 3


def test_a_rejection_is_kept_and_left_off_the_list(ctx):
    created = save_application(
        ctx,
        {
            "title": "Backend Engineer",
            "company_name": "LTK",
            "applied_on": "18/08/2025",
            "rejected_on": "18/08/2025",
        },
    )
    assert created["status"] == "rejection_received"
    stored = ctx.db.get_application(created["id"])
    assert stored.title == "Backend Engineer"
    assert [event.event_type for event in stored.events] == [
        "application_submitted",
        "rejection_received",
    ]
    assert list_applications(ctx, {})["applications"] == []
    assert get_application(ctx, {"id": created["id"]})["title"] == "Backend Engineer"
    rejected_list = list_applications(ctx, {"status": "rejection_received"})
    assert [item["title"] for item in rejected_list["applications"]] == ["Backend Engineer"]
    assert summary(ctx, {})["by_status"]["rejection_received"] == 1

    kept = save_application(ctx, {"title": "Platform Engineer", "company_name": "Example"})
    rejected = save_event(
        ctx,
        {
            "application_id": kept["id"],
            "event_type": "rejection_received",
            "occurred_on": "2025-09-01",
            "notes": "",
        },
    )
    assert rejected["status"] == "rejection_received"
    assert ctx.db.get_application(kept["id"]).title == "Platform Engineer"
    assert list_applications(ctx, {"query": "Platform"})["total"] == 0


def test_every_event_type_fits_the_schema(ctx):
    created = save_application(ctx, {"title": "Platform Engineer", "company_name": "Example"})
    current = created
    for index, event_type in enumerate(EVENT_TYPES, start=1):
        current = save_event(
            ctx,
            {
                "application_id": created["id"],
                "event_type": event_type,
                "occurred_on": f"2025-01-{index:02d}",
                "notes": "",
            },
        )
    assert current["status"] == EVENT_TYPES[-1]
    assert len(current["events"]) == len(EVENT_TYPES)


def test_shared_company_survives_deleting_one_application(ctx):
    first = save_application(ctx, {"title": "Data Engineer", "company_name": "Google"})
    second = save_application(ctx, {"title": "Data Analyst", "company_name": "google"})
    assert first["company_name"] == "Google"
    assert second["company_name"] == "Google"
    delete_application(ctx, {"id": first["id"]})
    remaining = ctx.db.conn.execute("SELECT name FROM companies").fetchall()
    assert [row["name"] for row in remaining] == ["Google"]
    assert get_application(ctx, {"id": second["id"]})["title"] == "Data Analyst"


def test_deleting_the_last_role_removes_the_company_and_recruiter(ctx):
    created = save_application(
        ctx,
        {
            "title": "Python Engineer",
            "company_name": "Alto Logica",
            "recruiter_name": "Sol Santoro",
        },
    )
    delete_application(ctx, {"id": created["id"]})
    assert ctx.db.conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 0
    assert ctx.db.conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 0
    assert ctx.db.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    with pytest.raises(NotFoundError):
        get_application(ctx, {"id": created["id"]})


def test_search_matches_recruiter_and_status_filter_is_derived(ctx):
    recent = (date.today() - timedelta(days=2)).strftime("%d/%m/%Y")
    save_application(
        ctx,
        {
            "title": "Senior Python AI Engineer",
            "company_name": "Proxify",
            "recruiter_name": "Lesya Zaparii",
            "invitation_on": recent,
            "chances": "Low",
            "source": "Linkedin",
        },
    )
    save_application(
        ctx,
        {
            "title": "Data Engineer",
            "company_name": "Google",
            "applied_on": "25/08/2025",
            "rejected_on": "01/09/2025",
            "source": "Google",
        },
    )
    found = list_applications(ctx, {"query": "lesya"})
    assert found["total"] == 1
    assert found["applications"][0]["status"] == "recruiter_contacted"

    rejected = list_applications(ctx, {"status": "rejection_received"})
    assert [item["title"] for item in rejected["applications"]] == ["Data Engineer"]
    stored = [item.title for item in ctx.db.list_applications()]
    assert stored == ["Senior Python AI Engineer", "Data Engineer"]

    with pytest.raises(DomainError):
        save_application(ctx, {"title": "   "})


def test_old_applications_without_a_reply_are_left_off_the_list(ctx):
    stale = (date.today() - timedelta(days=22)).strftime("%d/%m/%Y")
    recent = (date.today() - timedelta(days=21)).strftime("%d/%m/%Y")
    save_application(ctx, {"title": "Forgotten", "company_name": "Old Co", "applied_on": stale})
    save_application(ctx, {"title": "Still waiting", "company_name": "New Co", "applied_on": recent})
    save_application(
        ctx,
        {
            "title": "They replied",
            "company_name": "Old Co",
            "invitation_on": stale,
        },
    )
    listed = list_applications(ctx, {})
    titles = [item["title"] for item in listed["applications"]]
    assert "Forgotten" not in titles
    assert "Still waiting" in titles
    assert "They replied" not in titles
    saved = save_application(
        ctx,
        {
            "id": next(item.id for item in ctx.db.list_applications() if item.title == "They replied"),
            "title": "They replied",
            "company_name": "Old Co",
            "favorite": True,
        },
    )
    assert saved["favorite"] is True
    listed_again = [item["title"] for item in list_applications(ctx, {})["applications"]]
    assert "They replied" in listed_again
    stored = get_application(
        ctx,
        {"id": next(item.id for item in ctx.db.list_applications() if item.title == "Forgotten")},
    )
    assert stored["title"] == "Forgotten"


def test_list_is_ordered_by_the_latest_event(ctx):
    today = date.today()
    save_application(
        ctx,
        {
            "title": "Applied later",
            "company_name": "EarnIn",
            "applied_on": (today - timedelta(days=2)).isoformat(),
        },
    )
    screened = save_application(
        ctx,
        {
            "title": "Screened recently",
            "company_name": "ITJuana",
            "applied_on": (today - timedelta(days=30)).isoformat(),
        },
    )
    save_event(
        ctx,
        {
            "application_id": screened["id"],
            "event_type": "screening",
            "occurred_on": (today - timedelta(days=1)).isoformat(),
            "notes": "",
        },
    )
    titles = [item["title"] for item in list_applications(ctx, {})["applications"]]
    assert titles == ["Screened recently", "Applied later"]
