from datetime import date

import pytest

from jobtracker.cv import db2cv_root
from jobtracker.letter import (
    compile_hand_letter,
    compile_letter_tex,
    letter_filename,
    letter_tex,
    named_letter_filename,
    load_letter,
    parse_hand_letter,
    today_letter_date,
)
from jobtracker.repository import Database
from jobtracker.domain import DomainError
from jobtracker.services import (
    Context,
    create_user,
    get_application,
    letter_save,
    letter_view,
    save_application,
    select_user,
    set_letter_link,
)


def test_a_saved_letter_stays_with_that_person_and_language(tmp_path):
    database = Database(tmp_path / "applications.db")
    ctx = Context(database)
    create_user(ctx, {"given_name": "Ada", "family_name": "Lovelace"})
    saved = letter_save(
        ctx,
        {
            "lang": "en",
            "recipient": "Analytical Engine",
            "dated_on": "20 December 2026",
            "body": "I am writing about the engineer role.",
        },
    )
    assert saved["candidate"] == "Ada Lovelace"
    assert saved["recipient"] == "Analytical Engine"
    assert saved["dated_on"] == "20 December 2026"
    assert saved["body"] == "I am writing about the engineer role."
    spanish = letter_view(ctx, {"lang": "es"})
    assert spanish["body"] == ""
    assert spanish["dated_on"] == today_letter_date()
    select_user(ctx, {"id": 1})
    shared = letter_view(ctx, {"lang": "en"})
    assert shared["recipient"] != "Analytical Engine"
    assert shared["dated_on"] == today_letter_date()
    database.close()


def test_today_is_the_letter_date():
    assert today_letter_date(date(2026, 12, 20)) == "December 20, 2026"


def test_the_hand_letter_becomes_the_cover_letter_fields():
    parsed = parse_hand_letter(
        "\\name{Ada Lovelace}\n\\location{London}\n\\recipient{Lab}\n\nA **role** line.\n\n\\vspace{1em}\n"
    )
    assert parsed["recipient"] == "Lab"
    assert parsed["location"] == "London"
    assert parsed["body"] == "A **role** line."


def test_the_letter_source_uses_the_cover_letter_template():
    source = letter_tex(
        {"recipient": "A & B", "dated_on": "20 December 2026", "body": "A **strong** note."},
        person={"given_name": "Ada", "family_name": "Lovelace", "email": "ada@example.com", "phone": "", "address": "London"},
    )
    assert r"\documentclass{lettercv}" in source
    assert r"\makeletterheader" in source
    assert r"\recipient{A \& B}" in source
    assert r"\textbf{strong}" in source
    assert r"\name{Ada Lovelace}" in source
    assert letter_filename("en") == "cover_letter_en.pdf"
    assert (
        named_letter_filename("A & B", {"given_name": "Ada", "family_name": "Lovelace"})
        == "cl_a_b_ada_lovelace.pdf"
    )


def test_the_shared_cover_letter_keeps_the_template_text(tmp_path):
    person = {"given_name": "Ada", "family_name": "Lovelace"}
    compile_hand_letter("en", out_root=tmp_path / "out", publish=tmp_path / "letters", company="Lab", person=person)
    written = (tmp_path / "out" / "en" / "letter.tex").read_text(encoding="utf-8")
    assert written == (db2cv_root() / "template" / "letter.tex").read_text(encoding="utf-8")
    assert (tmp_path / "letters" / "cover_letter_en.pdf").is_file()
    assert (tmp_path / "letters" / "cl_lab_ada_lovelace.pdf").is_file()


def test_compiling_a_letter_writes_a_pdf(tmp_path):
    document = load_letter(tmp_path / "missing.json")
    document["languages"]["en"] = {
        "recipient": "Analytical Engine",
        "dated_on": "20 December 2026",
        "body": "I am writing about the engineer role.",
    }
    result = compile_letter_tex(
        "en",
        document=document,
        person={"given_name": "Ada", "family_name": "Lovelace", "email": "ada@example.com", "phone": "", "address": "London"},
        out_root=tmp_path / "out",
        publish=tmp_path / "letters",
    )
    pdf = tmp_path / "out" / "en" / "cover_letter_en.pdf"
    copy = tmp_path / "letters" / "cl_analytical_engine_ada_lovelace.pdf"
    assert pdf.is_file()
    assert (tmp_path / "letters" / "cover_letter_en.pdf").is_file()
    assert copy.is_file()
    assert copy.read_bytes() == pdf.read_bytes()
    assert result["pdf"] == str(pdf)
    assert result["copy"] == str(copy)


def test_a_letter_and_an_application_attach_from_either_side(tmp_path):
    database = Database(tmp_path / "applications.db")
    ctx = Context(database)
    create_user(ctx, {"given_name": "Ada", "family_name": "Lovelace"})
    letter_save(
        ctx,
        {
            "lang": "en",
            "recipient": "Analytical Engine",
            "dated_on": "December 20, 2026",
            "body": "I am writing about the engineer role.",
        },
    )
    created = save_application(ctx, {"title": "Engineer", "company_name": "Analytical Engine", "applied_on": date.today().isoformat()})
    opened = letter_view(ctx, {"lang": "en"})
    assert opened["applications"][0]["id"] == created["id"]
    assert opened["applications"][0]["attached"] is False
    assert created["letters"][0]["lang"] == "en"
    assert created["letters"][0]["attached"] is False

    linked = set_letter_link(ctx, {"application_id": created["id"], "lang": "en", "attached": True})
    assert linked["attached"] is True
    from_application = get_application(ctx, {"id": created["id"]})
    assert from_application["letters"][0]["attached"] is True
    from_letter = letter_view(ctx, {"lang": "en"})
    assert from_letter["applications"][0]["attached"] is True

    set_letter_link(ctx, {"application_id": created["id"], "lang": "en", "attached": False})
    assert get_application(ctx, {"id": created["id"]})["letters"][0]["attached"] is False
    assert letter_view(ctx, {"lang": "en"})["applications"][0]["attached"] is False

    with pytest.raises(DomainError):
        set_letter_link(ctx, {"application_id": created["id"], "lang": "es", "attached": True})
    database.close()
