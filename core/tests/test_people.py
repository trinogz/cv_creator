from datetime import date

from jobtracker.repository import Database
from jobtracker.services import (
    Context,
    create_user,
    list_applications,
    list_users,
    save_application,
    select_user,
)


def test_a_new_person_starts_without_the_first_persons_applications(tmp_path):
    database = Database(tmp_path / "applications.db")
    ctx = Context(database)
    save_application(ctx, {"title": "Backend Engineer", "company_name": "LTK", "applied_on": date.today().isoformat()})
    created = create_user(ctx, {"given_name": "Ada", "family_name": "Lovelace"})
    assert created["people_section"] is True
    assert created["active_id"] != 1
    assert list_applications(ctx, {})["applications"] == []
    select_user(ctx, {"id": 1})
    titles = [item["title"] for item in list_applications(ctx, {})["applications"]]
    assert titles == ["Backend Engineer"]
    assert list_users(ctx, {})["people_section"] is True
    database.close()


def test_existing_applications_stay_with_the_first_person(tmp_path):
    path = tmp_path / "applications.db"
    database = Database(path)
    ctx = Context(database)
    save_application(ctx, {"title": "Data Engineer", "company_name": "Google"})
    database.close()

    reopened = Database(path)
    row = reopened.conn.execute("SELECT user_id FROM applications").fetchone()
    assert row["user_id"] == 1
    assert reopened.conn.execute("SELECT COUNT(*) AS n FROM applications").fetchone()["n"] == 1
    reopened.close()
