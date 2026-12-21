import pytest

from jobtracker.domain import DomainError
from jobtracker.repository import Database
from jobtracker.services import Context, list_templates, select_template


def test_latex_is_the_template_in_use_and_the_others_stay_closed(tmp_path):
    database = Database(tmp_path / "applications.db")
    ctx = Context(database)
    catalog = list_templates(ctx, {})
    assert catalog["selected"] == "latex"
    ready = {item["id"]: item["ready"] for item in catalog["templates"]}
    assert ready == {"latex": True, "word": False, "pdf": False}
    with pytest.raises(DomainError, match="not connected"):
        select_template(ctx, {"id": "word"})
    assert list_templates(ctx, {})["selected"] == "latex"
    database.close()
