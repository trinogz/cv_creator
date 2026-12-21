import json

from jobtracker.cv import export_document, export_markdown
from jobtracker.repository import Database
from jobtracker.services import Context, create_user, cv_export


def _document() -> dict:
    return {
        "contractVersion": 1,
        "person": {"given_name": "Ada", "family_name": "Lovelace"},
        "roles": {"python_web_developer": {"en": {"tagline": "Web", "headline": ""}}},
        "jobs": [
            {
                "start_date": "2020-01-01",
                "end_date": None,
                "sort_order": 0,
                "translations": {"en": {"company": "Lab", "title": "Engineer"}},
                "skills": ["Python"],
                "activities": [
                    {"texts": {"python_web_developer": {"en": "Shown line"}}, "enabled": True},
                    {"texts": {"python_web_developer": {"en": "Commented line"}}, "enabled": False},
                ],
            }
        ],
        "education": [],
        "talks": [],
        "projects": [],
        "languages": [],
    }


def _texts(document: dict) -> list[str]:
    return [item["texts"]["python_web_developer"]["en"] for item in document["jobs"][0]["activities"]]


def test_export_leaves_commented_descriptions_out_unless_asked():
    document = _document()
    assert _texts(export_document(document, include_commented=False)) == ["Shown line"]
    kept = export_document(document, include_commented=True)
    assert _texts(kept) == ["Shown line", "Commented line"]
    assert _texts(document) == ["Shown line", "Commented line"]


def test_markdown_export_follows_the_commented_choice():
    document = _document()
    plain = export_markdown(document, "python_web_developer", "en", include_commented=False)
    assert "# Ada Lovelace" in plain
    assert "- Shown line" in plain
    assert "Commented line" not in plain
    marked = export_markdown(document, "python_web_developer", "en", include_commented=True)
    assert "- Commented line *(commented)*" in marked


def test_export_uses_the_active_persons_cv(tmp_path):
    database = Database(tmp_path / "applications.db")
    ctx = Context(database)
    created = create_user(ctx, {"given_name": "Ada", "family_name": "Lovelace"})
    path = tmp_path / "people" / str(created["active_id"]) / "cv.json"
    path.write_text(json.dumps(_document()), encoding="utf-8")
    exported = cv_export(ctx, {})
    assert exported["filename"] == "cv.json"
    assert _texts(exported["document"]) == ["Shown line"]
    included = cv_export(ctx, {"include_commented": True})
    assert _texts(included["document"]) == ["Shown line", "Commented line"]
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert _texts(stored) == ["Shown line", "Commented line"]
    markdown = cv_export(ctx, {"format": "markdown", "role": "python_web_developer", "lang": "en"})
    assert markdown["filename"] == "cv.md"
    assert "- Shown line" in markdown["markdown"]
    assert "Commented line" not in markdown["markdown"]
    database.close()
