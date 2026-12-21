"""Application services. Desktop and web adapters should call these functions."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterator

from jobtracker.domain import (
    STATUS_VALUES,
    Application,
    ApplicationInput,
    DomainError,
    NewEvent,
    NotFoundError,
    is_logically_deleted,
    is_status_too_old,
    latest_activity,
    parse_favorite,
    clean_company,
    clean_employment,
    clean_optional_name,
    clean_source,
    parse_chance,
    parse_compensation,
    parse_date,
    parse_event_type,
    require_title,
    normalize_notes,
)
from jobtracker.cv import (
    annotate_skills,
    bind_cv_files,
    blank_document,
    template_jobs,
    apply_activity_edit,
    apply_copy_edit,
    apply_education_edit,
    apply_skill_edit,
    catalog as cv_catalog_document,
    db2cv_root,
    export_document,
    export_markdown,
    load_document,
    load_toggles,
    pdf_path,
    pdf_report,
    project_root,
    reset_cv_files,
    retarget_toggles,
    save_toggles,
    set_skill_enabled,
    view_document,
    write_document,
)
from jobtracker.repository import Database
from jobtracker.letter import (
    apply_letter_edit,
    compile_hand_letter,
    hand_letter,
    letter_path,
    letter_report,
    letter_sources,
    load_letter,
    seeded_letter,
    view_letter,
    write_letter,
    written_letters,
)
from jobtracker.renderers import catalog as template_catalog
from jobtracker.renderers import compile_cv, compile_letter
from jobtracker.renderers import renderer as template_renderer


@dataclass
class Context:
    db: Database
    sample_csv: str | None = None


def ping(_ctx: Context, _params: dict) -> dict:
    return {"status": "ok"}


def meta(ctx: Context, _params: dict) -> dict:
    applications = ctx.db.list_applications()
    return {
        "schema_version": ctx.db.schema_version(),
        "sample_csv": ctx.sample_csv,
        "application_count": len(applications),
    }


def summary(ctx: Context, _params: dict) -> dict:
    stored = ctx.db.list_applications()
    applications = _visible(stored)
    by_status = {status: 0 for status in _status_order()}
    by_chances = {"low": 0, "low_medium": 0, "medium": 0, "high": 0, "unset": 0}
    sources: set[str] = set()
    for application in applications:
        by_status[application.status] = by_status.get(application.status, 0) + 1
        if application.chances is None:
            by_chances["unset"] += 1
        else:
            by_chances[application.chances] += 1
    for application in stored:
        if application.source:
            for part in application.source.split(","):
                text = part.strip()
                if text:
                    sources.add(text)
    by_status["rejection_received"] = sum(1 for item in stored if is_logically_deleted(item))
    return {
        "total": len(applications),
        "by_status": by_status,
        "by_chances": by_chances,
        "sources": sorted(sources, key=str.casefold),
    }


def list_applications(ctx: Context, params: dict) -> dict:
    query = str(params.get("query") or "").strip()
    status = _optional_filter(params.get("status"))
    chances = _optional_filter(params.get("chances"))
    source = _optional_filter(params.get("source"))
    if status is not None and status not in STATUS_VALUES:
        raise DomainError("Unknown status.")
    if chances == "unset":
        stored_chances: str | None = "unset"
    elif chances is None:
        stored_chances = None
    else:
        stored_chances = parse_chance(chances)
    stored = ctx.db.list_applications(
        query=query,
        chances=stored_chances,
        source=source,
    )
    if status == "rejection_received":
        applications = [item for item in stored if is_logically_deleted(item)]
    else:
        applications = _visible(stored)
        if status is not None:
            applications = [item for item in applications if item.status == status]
    applications.sort(key=lambda item: (*latest_activity(item), item.id), reverse=True)
    return {
        "applications": _with_letters(ctx, applications),
        "total": len(applications),
    }


def _visible(applications: list[Application], today: date | None = None) -> list[Application]:
    current = today or date.today()
    return [
        item
        for item in applications
        if not is_logically_deleted(item) and not is_status_too_old(item, current)
    ]


def get_application(ctx: Context, params: dict) -> dict:
    application = ctx.db.get_application(_require_int(params.get("id"), "Application"))
    return _with_letters(ctx, [application])[0]


def save_application(ctx: Context, params: dict) -> dict:
    data = _input_from_params(params)
    if params.get("id") is None:
        events = _initial_events(params)
        return _with_letters(ctx, [ctx.db.insert_application(data, events)])[0]
    for key in ("applied_on", "invitation_on", "rejected_on"):
        if _present(params.get(key)):
            raise DomainError("Add dates on the timeline when editing an application.")
    application_id = _require_int(params.get("id"), "Application")
    return _with_letters(ctx, [ctx.db.update_application(application_id, data)])[0]


def delete_application(ctx: Context, params: dict) -> dict:
    ctx.db.delete_application(_require_int(params.get("id"), "Application"))
    return {"deleted": True}


def save_event(ctx: Context, params: dict) -> dict:
    event = NewEvent(
        event_type=parse_event_type(params.get("event_type")),
        occurred_on=_require_date(params.get("occurred_on")),
        notes=normalize_notes(params.get("notes"), limit=2000, label="Event notes"),
    )
    if params.get("id") is None:
        application_id = _require_int(params.get("application_id"), "Application")
        return _with_letters(ctx, [ctx.db.insert_event(application_id, event)])[0]
    return _with_letters(ctx, [ctx.db.update_event(_require_int(params.get("id"), "Event"), event)])[0]


def delete_event(ctx: Context, params: dict) -> dict:
    return _with_letters(ctx, [ctx.db.delete_event(_require_int(params.get("id"), "Event"))])[0]


def _with_letters(ctx: Context, applications: list[Application]) -> list[dict]:
    written = written_letters(_letter_document(ctx, _letter_paths(ctx)))
    links = ctx.db.letter_links()
    payloads = []
    for item in applications:
        payload = item.to_dict()
        attached = links.get(item.id, set())
        payload["letters"] = [{**letter, "attached": letter["lang"] in attached} for letter in written]
        payloads.append(payload)
    return payloads


def _input_from_params(params: dict, import_key: str | None = None) -> ApplicationInput:
    return ApplicationInput(
        company_name=clean_company(params.get("company_name")),
        title=require_title(params.get("title")),
        employment_type=clean_employment(params.get("employment_type")),
        source=clean_source(params.get("source")),
        recruiter_name=clean_optional_name(params.get("recruiter_name"), "Recruiter"),
        compensation=parse_compensation(params.get("compensation_text")),
        chances=parse_chance(params.get("chances")),
        notes=normalize_notes(params.get("notes")),
        import_key=import_key,
        favorite=parse_favorite(params.get("favorite")),
    )


def _initial_events(params: dict) -> list[NewEvent]:
    events: list[NewEvent] = []
    applied = parse_date(params.get("applied_on"))
    invitation = parse_date(params.get("invitation_on"))
    rejected = parse_date(params.get("rejected_on"))
    if applied:
        events.append(NewEvent("application_submitted", applied, ""))
    if invitation:
        events.append(NewEvent("recruiter_contacted", invitation, ""))
    if rejected:
        events.append(NewEvent("rejection_received", rejected, ""))
    events.sort(key=lambda event: (event.occurred_on, _pipeline_index(event.event_type)))
    return events


def _pipeline_index(event_type: str) -> int:
    from jobtracker.domain import PIPELINE_ORDER

    return PIPELINE_ORDER[event_type]


def _require_date(value: object) -> str:
    parsed = parse_date(value)
    if parsed is None:
        raise DomainError("Event date is required.")
    return parsed


def _require_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise DomainError(f"{label} is required.")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    raise DomainError(f"{label} is required.")


def _optional_filter(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text == "all":
        return None
    return text


def _present(value: object) -> bool:
    return value is not None and str(value).strip() != ""


def cv_catalog(ctx: Context, _params: dict) -> dict:
    with _cv_scope(ctx):
        return cv_catalog_document()


def cv_view(ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    with _cv_scope(ctx):
        view = annotate_skills(view_document(load_document(), role, lang), load_toggles())
        return _with_pdf(view, role, lang)


def cv_export(ctx: Context, params: dict) -> dict:
    include_commented = params.get("include_commented") is True
    fmt = str(params.get("format") or "json").strip() or "json"
    with _cv_scope(ctx):
        document = load_document()
        if fmt == "markdown":
            role, lang = _cv_choice(params)
            return {
                "filename": "cv.md",
                "markdown": export_markdown(document, role, lang, include_commented=include_commented),
            }
        if fmt != "json":
            raise DomainError("Choose JSON or Markdown.")
        exported = export_document(document, include_commented=include_commented)
    return {"filename": "cv.json", "document": exported}


def cv_compile(ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    with _cv_scope(ctx):
        out_root = Path(params["out_root"]) if params.get("out_root") else _cv_out_root()
        return compile_cv(
            role,
            lang,
            out_root=out_root,
            template_id=ctx.db.selected_template(),
        )


def list_templates(ctx: Context, _params: dict) -> dict:
    return template_catalog(ctx.db.selected_template())


def select_template(ctx: Context, params: dict) -> dict:
    template_id = str(params.get("id") or "").strip()
    chosen = template_renderer(template_id)
    if not chosen["ready"]:
        raise DomainError(f"{chosen['name']} is not connected yet.")
    ctx.db.set_template(template_id)
    return template_catalog(ctx.db.selected_template())


def letter_view(ctx: Context, params: dict) -> dict:
    lang = _letter_lang(params)
    paths = _letter_paths(ctx)
    document = _letter_document(ctx, paths)
    view = view_letter(document, lang, candidate=_candidate_name(ctx))
    view.update(letter_report(lang, out_root=paths["out_root"], sources=letter_sources(paths["document"])))
    links = ctx.db.letter_links()
    stored = ctx.db.list_applications()
    stored.sort(key=lambda item: (*latest_activity(item), item.id), reverse=True)
    view["applications"] = [
        {
            "id": item.id,
            "company_name": item.company_name,
            "title": item.title,
            "attached": lang in links.get(item.id, set()),
        }
        for item in stored
    ]
    return view


def set_letter_link(ctx: Context, params: dict) -> dict:
    lang = _letter_lang(params)
    application_id = _require_int(params.get("application_id"), "Application")
    attached = bool(params.get("attached"))
    document = _letter_document(ctx, _letter_paths(ctx))
    if attached and lang not in {item["lang"] for item in written_letters(document)}:
        raise DomainError("Write the cover letter before attaching it.")
    ctx.db.set_letter_link(application_id, lang, attached)
    return {"application_id": application_id, "lang": lang, "attached": attached}


def letter_save(ctx: Context, params: dict) -> dict:
    lang = _letter_lang(params)
    paths = _letter_paths(ctx)
    document = _letter_document(ctx, paths)
    apply_letter_edit(
        document,
        lang,
        recipient=str(params.get("recipient") or ""),
        dated_on=str(params.get("dated_on") or ""),
        body=str(params.get("body") or ""),
    )
    write_letter(document, paths["document"])
    return letter_view(ctx, {"lang": lang})


def letter_compile(ctx: Context, params: dict) -> dict:
    lang = _letter_lang(params)
    paths = _letter_paths(ctx)
    user = ctx.db.get_user(ctx.db.active_user_id())
    chosen = template_renderer(ctx.db.selected_template() or "latex")
    if not chosen["ready"] or chosen["id"] != "latex":
        raise DomainError(f"{chosen['name']} is not connected yet.")
    document = _letter_document(ctx, paths)
    person = _letter_person(ctx)
    company = str(((document.get("languages") or {}).get(lang) or {}).get("recipient") or "")
    if user["shared_cv"] and not paths["document"].is_file():
        compile_hand_letter(
            lang,
            out_root=paths["out_root"],
            publish=paths["publish"],
            company=company or hand_letter().get("recipient") or "",
            person=person,
        )
    else:
        compile_letter(
            lang,
            document=document,
            person=person,
            out_root=paths["out_root"],
            publish=paths["publish"],
            template_id=chosen["id"],
            publish_generic=bool(user["shared_cv"]),
        )
    return letter_view(ctx, {"lang": lang})


def letter_pdf_file(ctx: Context, lang: str) -> Path:
    paths = _letter_paths(ctx)
    path = letter_path(lang, out_root=paths["out_root"])
    if not path.is_file():
        raise NotFoundError("Compile the cover letter before opening the PDF.")
    return path


def _letter_lang(params: dict) -> str:
    lang = str(params.get("lang") or "").strip()
    if not lang:
        raise DomainError("Choose a language.")
    return lang


def _candidate_name(ctx: Context) -> str:
    prepare_people(ctx)
    user = ctx.db.get_user(ctx.db.active_user_id())
    return " ".join(part for part in (user.get("given_name") or "", user.get("family_name") or "") if part)


def _letter_person(ctx: Context) -> dict:
    user = ctx.db.get_user(ctx.db.active_user_id())
    person = dict(user)
    if user["shared_cv"] and not str(person.get("address") or "").strip():
        person["address"] = hand_letter().get("location") or ""
    return person


def _letter_document(ctx: Context, paths: dict) -> dict:
    if paths["document"].is_file():
        return load_letter(paths["document"])
    user = ctx.db.get_user(ctx.db.active_user_id())
    if user["shared_cv"]:
        return seeded_letter()
    return load_letter(paths["document"])


def _letter_paths(ctx: Context) -> dict:
    prepare_people(ctx)
    user = ctx.db.get_user(ctx.db.active_user_id())
    if user["shared_cv"]:
        base = Path(__file__).resolve().parents[2] / ".dev" if ctx.db.path == ":memory:" else Path(ctx.db.path).parent
        return {
            "document": base / "letter.json",
            "out_root": base / "letter",
            "publish": project_root() / "documents",
        }
    folder = person_folder(ctx, user["id"])
    folder.mkdir(parents=True, exist_ok=True)
    return {
        "document": folder / "letter.json",
        "out_root": folder / "letter",
        "publish": project_root() / "documents",
    }


def cv_save_activity(ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    with _cv_scope(ctx):
        document = load_document()
        view = apply_activity_edit(
            document,
            role,
            lang,
            sort_order=params.get("sort_order"),
            op=str(params.get("op") or ""),
            index=params.get("index"),
            body=str(params.get("body") or ""),
            skill=str(params.get("skill") or ""),
            skills=params.get("skills") if isinstance(params.get("skills"), list) else None,
        )
        write_document(document)
        return _with_pdf(annotate_skills(view, load_toggles()), role, lang)


def cv_save_copy(ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    with _cv_scope(ctx):
        document = load_document()
        view = apply_copy_edit(
            document,
            role,
            lang,
            tagline=str(params.get("tagline") or ""),
            headline=str(params.get("headline") or ""),
        )
        write_document(document)
        return _with_pdf(annotate_skills(view, load_toggles()), role, lang)


def cv_save_education(ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    with _cv_scope(ctx):
        document = load_document()
        apply_education_edit(
            document,
            lang,
            op=str(params.get("op") or ""),
            index=params.get("index"),
            period=str(params.get("period") or ""),
            title=str(params.get("title") or ""),
            detail=str(params.get("detail") or ""),
        )
        write_document(document)
        view = view_document(document, role, lang)
        return _with_pdf(annotate_skills(view, load_toggles()), role, lang)


def cv_save_skills(ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    with _cv_scope(ctx):
        return _save_skills(params, role, lang)


def _save_skills(params: dict, role: str, lang: str) -> dict:
    document = load_document()
    op = str(params.get("op") or "")
    scope = str(params.get("scope") or "")
    name = str(params.get("name") or "")
    toggles = load_toggles()
    if op in {"enable", "disable"}:
        view = view_document(document, role, lang)
        if scope == "job":
            orders = [params.get("sort_order")]
        else:
            orders = [job["sort_order"] for job in view["jobs"] if name in job["skills"]]
        set_skill_enabled(toggles, orders, name, op == "enable")
        save_toggles(toggles)
        return _with_pdf(annotate_skills(view, toggles), role, lang)
    view = apply_skill_edit(
        document,
        role,
        lang,
        scope=scope,
        op=op,
        name=name,
        new_name=str(params.get("new_name") or ""),
        sort_order=params.get("sort_order"),
        skills=params.get("skills") if isinstance(params.get("skills"), list) else [],
    )
    if op == "remove":
        retarget_toggles(toggles, remove=name.strip())
    elif op == "rename":
        retarget_toggles(toggles, rename=(name.strip(), str(params.get("new_name") or "").strip()))
    elif scope == "job":
        keep = {
            str(item.get("sort_order")): list(item.get("skills") or [])
            for item in document.get("jobs") or []
        }
        retarget_toggles(toggles, keep=keep)
    write_document(document)
    save_toggles(toggles)
    return _with_pdf(annotate_skills(view, toggles), role, lang)


def cv_pdf_file(ctx: Context, role: str, lang: str) -> Path:
    with _cv_scope(ctx):
        path = pdf_path(role, lang, out_root=_cv_out_root())
        if not path.is_file():
            raise NotFoundError("Compile the CV before opening the PDF.")
        return path


def _cv_choice(params: dict) -> tuple[str, str]:
    role = str(params.get("role") or "").strip()
    lang = str(params.get("lang") or "").strip()
    if not role or not lang:
        raise DomainError("Choose a role and a language.")
    return role, lang


def _with_pdf(view: dict, role: str, lang: str) -> dict:
    view["template_jobs"] = template_jobs() if _shared_active() else []
    view.update(pdf_report(role, lang, out_root=_cv_out_root()))
    return view


def _cv_out_root() -> Path:
    from jobtracker.cv import _CV_FILES

    files = _CV_FILES.get()
    if files and files.get("out_root"):
        return Path(files["out_root"])
    return Path(__file__).resolve().parents[2] / ".dev" / "cv"


def _shared_active() -> bool:
    from jobtracker.cv import using_shared_cv

    return using_shared_cv()


@contextmanager
def _cv_scope(ctx: Context) -> Iterator[None]:
    prepare_people(ctx)
    user = ctx.db.get_user(ctx.db.active_user_id())
    if user["shared_cv"]:
        token = bind_cv_files(None)
    else:
        folder = person_folder(ctx, user["id"])
        folder.mkdir(parents=True, exist_ok=True)
        document = folder / "cv.json"
        if not document.is_file():
            write_document(blank_document(user), document)
        token = bind_cv_files(
            {
                "shared": False,
                "document": str(document),
                "toggles": str(folder / "cv-skill-toggles.json"),
                "out_root": str(folder / "pdf"),
                "publish": str(project_root() / "documents"),
            }
        )
    try:
        yield
    finally:
        reset_cv_files(token)


def person_folder(ctx: Context, user_id: int) -> Path:
    if ctx.db.path == ":memory:":
        base = Path(__file__).resolve().parents[2] / ".dev"
    else:
        base = Path(ctx.db.path).parent
    return base / "people" / str(user_id)


def prepare_people(ctx: Context) -> None:
    shared = db2cv_root() / "data" / "cv.json"
    if not shared.is_file():
        return
    try:
        document = load_document(shared)
    except DomainError:
        return
    person = document.get("person") or {}
    if isinstance(person, dict):
        ctx.db.fill_blank_shared_person(person)


def list_users(ctx: Context, _params: dict) -> dict:
    prepare_people(ctx)
    users = ctx.db.list_users()
    return {
        "users": users,
        "active_id": ctx.db.active_user_id(),
        "people_section": len(users) > 1,
    }


def create_user(ctx: Context, params: dict) -> dict:
    prepare_people(ctx)
    given = _person_name(params.get("given_name"), "Given name")
    family = _person_name(params.get("family_name"), "Family name")
    user = ctx.db.create_user(given, family)
    folder = person_folder(ctx, user["id"])
    folder.mkdir(parents=True, exist_ok=True)
    template = None
    shared = db2cv_root() / "data" / "cv.json"
    if shared.is_file():
        try:
            template = load_document(shared)
        except DomainError:
            template = None
    write_document(blank_document(user, template), folder / "cv.json")
    ctx.db.set_active_user(user["id"])
    return list_users(ctx, {})


def save_user(ctx: Context, params: dict) -> dict:
    user_id = _require_int(params.get("id"), "Person")
    current = ctx.db.get_user(user_id)
    fields = {
        "given_name": _person_name(params.get("given_name"), "Given name"),
        "family_name": _person_name(params.get("family_name"), "Family name"),
        "email": _optional_person(params.get("email")),
        "phone": _optional_person(params.get("phone")),
        "linkedin": _optional_person(params.get("linkedin")),
        "github": _optional_person(params.get("github")),
        "address": _optional_person(params.get("address")),
    }
    user = ctx.db.update_user(user_id, fields)
    _sync_person_document(ctx, user if not current["shared_cv"] else user)
    return list_users(ctx, {})


def select_user(ctx: Context, params: dict) -> dict:
    user_id = _require_int(params.get("id"), "Person")
    ctx.db.set_active_user(user_id)
    return list_users(ctx, {})


def delete_user(ctx: Context, params: dict) -> dict:
    user_id = _require_int(params.get("id"), "Person")
    user = ctx.db.get_user(user_id)
    if user["shared_cv"]:
        raise DomainError("The first person stays.")
    folder = person_folder(ctx, user_id)
    ctx.db.delete_user(user_id)
    if folder.is_dir():
        import shutil

        shutil.rmtree(folder)
    return list_users(ctx, {})


def _sync_person_document(ctx: Context, user: dict) -> None:
    if user["shared_cv"]:
        path = db2cv_root() / "data" / "cv.json"
    else:
        path = person_folder(ctx, user["id"]) / "cv.json"
    if not path.is_file():
        return
    document = load_document(path)
    person = document.get("person") if isinstance(document.get("person"), dict) else {}
    person.update(
        {
            "given_name": user["given_name"],
            "family_name": user["family_name"],
            "email": user["email"],
            "phone": user["phone"],
            "linkedin": user["linkedin"],
            "github": user["github"],
            "address": user["address"],
        }
    )
    document["person"] = person
    write_document(document, path)


def _person_name(value: object, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise DomainError(f"{label} is required.")
    if len(text) > 80:
        raise DomainError(f"{label} must be 80 characters or fewer.")
    return text


def _optional_person(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _status_order() -> list[str]:
    from jobtracker.domain import EVENT_TYPES

    return [*EVENT_TYPES, "no_status"]
