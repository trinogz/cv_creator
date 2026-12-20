"""Application services. Desktop and web adapters should call these functions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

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
    template_jobs,
    apply_activity_edit,
    apply_skill_edit,
    catalog as cv_catalog_document,
    compile_tex,
    load_document,
    load_toggles,
    pdf_path,
    pdf_report,
    retarget_toggles,
    save_toggles,
    set_skill_enabled,
    view_document,
    write_document,
)
from jobtracker.repository import Database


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
        if application.source:
            sources.add(application.source)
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
        "applications": [item.to_dict() for item in applications],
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
    return application.to_dict()


def save_application(ctx: Context, params: dict) -> dict:
    data = _input_from_params(params)
    if params.get("id") is None:
        events = _initial_events(params)
        return ctx.db.insert_application(data, events).to_dict()
    for key in ("applied_on", "invitation_on", "rejected_on"):
        if _present(params.get(key)):
            raise DomainError("Add dates on the timeline when editing an application.")
    application_id = _require_int(params.get("id"), "Application")
    return ctx.db.update_application(application_id, data).to_dict()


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
        return ctx.db.insert_event(application_id, event).to_dict()
    return ctx.db.update_event(_require_int(params.get("id"), "Event"), event).to_dict()


def delete_event(ctx: Context, params: dict) -> dict:
    return ctx.db.delete_event(_require_int(params.get("id"), "Event")).to_dict()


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


def cv_catalog(_ctx: Context, _params: dict) -> dict:
    return cv_catalog_document()


def cv_view(_ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    view = annotate_skills(view_document(load_document(), role, lang), load_toggles())
    return _with_pdf(view, role, lang)


def cv_compile(_ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
    out_root = Path(params["out_root"]) if params.get("out_root") else _cv_out_root()
    return compile_tex(role, lang, out_root=out_root)


def cv_save_activity(_ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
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


def cv_save_skills(_ctx: Context, params: dict) -> dict:
    role, lang = _cv_choice(params)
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


def cv_pdf_file(role: str, lang: str) -> Path:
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
    view["template_jobs"] = template_jobs()
    view.update(pdf_report(role, lang, out_root=_cv_out_root()))
    return view


def _cv_out_root() -> Path:
    return Path(__file__).resolve().parents[2] / ".dev" / "cv"


def _status_order() -> list[str]:
    from jobtracker.domain import EVENT_TYPES

    return [*EVENT_TYPES, "no_status"]
