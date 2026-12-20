from pathlib import Path

import pytest

from jobtracker.repository import Database
from jobtracker.services import Context, list_applications, save_application
from jobtracker.csv_import import import_csv

SAMPLE = Path(__file__).resolve().parents[2] / "application.csv"


@pytest.fixture
def ctx(tmp_path):
    database = Database(tmp_path / "applications.db")
    context = Context(database, sample_csv=str(SAMPLE))
    yield context
    database.close()


def test_sample_spreadsheet_round_trip(ctx):
    first = import_csv(ctx, {"path": str(SAMPLE)})
    assert first == {"imported": 16, "skipped": 0, "failed": 0, "errors": []}

    stored = [item.to_dict() for item in ctx.db.list_applications()]
    assert len(stored) == 16
    statuses = [item["status"] for item in stored]
    assert statuses.count("application_submitted") == 11
    assert statuses.count("recruiter_contacted") == 3
    assert statuses.count("rejection_received") == 2
    chances = [item["chances"] or "unset" for item in stored]
    assert chances.count("low") == 10
    assert chances.count("low_medium") == 1
    assert chances.count("medium") == 2
    assert chances.count("high") == 0
    assert chances.count("unset") == 3
    assert sorted({item["source"] for item in stored if item["source"]}) == [
        "Google",
        "Linkedin",
        "Linkedin/Greenhouse",
    ]

    by_title = {item["title"]: item for item in stored}

    varicent = by_title["Staff Gen AI Developer"]
    assert varicent["company_name"] == "Varicent"
    assert varicent["status"] == "rejection_received"
    assert varicent["notes"] == "CV Ugly"
    assert [event["occurred_on"] for event in varicent["events"]] == [
        "2025-08-18",
        "2025-08-24",
    ]
    assert list_applications(ctx, {"query": "varicent"})["total"] == 0

    unknown = next(item for item in stored if item["company_name"] is None)
    assert unknown["title"] == "Senior Software Engineer"
    assert unknown["status"] == "application_submitted"

    ltk = by_title["Backend Engineer"]
    assert ltk["recruiter_name"] == "Aryan Agrawal"
    assert ltk["chances"] == "medium"
    assert ltk["applied_on"] is None
    assert ltk["status"] == "recruiter_contacted"
    assert ltk["events"][0]["notes"] == ""
    assert ltk["events"][0]["occurred_on"] == "2025-08-24"

    salesloft = by_title["Data Scientist"]
    assert salesloft["source"] == "Linkedin/Greenhouse"
    assert salesloft["applied_on"] == "2026-08-31"

    assert ctx.db.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 18
    assert ctx.db.conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 14
    assert ctx.db.conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 4

    second = import_csv(ctx, {"path": str(SAMPLE)})
    assert second["imported"] == 0
    assert second["skipped"] == 16
    assert len(ctx.db.list_applications()) == 16


def test_reimport_does_not_overwrite_edits(ctx):
    import_csv(ctx, {"path": str(SAMPLE)})
    original = next(item for item in ctx.db.list_applications() if item.company_name == "LTK")
    save_application(
        ctx,
        {
            "id": original.id,
            "company_name": original.company_name,
            "title": original.title,
            "recruiter_name": original.recruiter_name,
            "employment_type": original.employment_type,
            "source": original.source,
            "chances": original.chances,
            "compensation_text": "",
            "notes": "Rewrote the CV",
        },
    )
    import_csv(ctx, {"path": str(SAMPLE)})
    updated = ctx.db.get_application(original.id)
    assert updated.notes == "Rewrote the CV"


def test_a_bad_row_does_not_block_the_rest(ctx):
    text = """company,recruiter,position,application_date,invitation_date,rejected_date,job_type,salary,platform,notes,chances
Acme,,Engineer,01/09/2025,,,,,Linkedin,,certain
Beta,,Analyst,02/09/2025,,,,,Linkedin,,Low
"""
    result = import_csv(ctx, {"csv_text": text})
    assert result["imported"] == 1
    assert result["failed"] == 1
    assert result["errors"][0]["row"] == 2
    stored = ctx.db.list_applications()
    assert [item.title for item in stored] == ["Analyst"]
    assert list_applications(ctx, {})["total"] == 0
