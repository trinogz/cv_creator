"""Read the db2cv contract and compile a role/language CV with its template.

The document stays in the db2cv project. Compilation copies
``db2cv/template`` (the hand-written CV) and fills the tagline and headline
for the selected role and language.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unicodedata
from datetime import datetime
from pathlib import Path

from jobtracker.domain import DomainError

LANGUAGES = (
    ("en", "English"),
    ("de", "Deutsch"),
    ("es", "Español"),
    ("pt", "Português"),
)


def db2cv_root() -> Path:
    override = os.environ.get("DB2CV_ROOT")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[4] / "db2cv"


def document_path() -> Path:
    return db2cv_root() / "data" / "cv.json"


def load_document() -> dict:
    path = document_path()
    if not path.is_file():
        raise DomainError(f"CV document not found at {path}.")
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise DomainError("CV document must be a JSON object.")
    return document


def catalog(document: dict | None = None) -> dict:
    source = ""
    if document is None:
        document = load_document()
        source = str(document_path())
    roles = []
    for slug, copy in (document.get("roles") or {}).items():
        names = {}
        if isinstance(copy, dict) and "tagline" not in copy and "headline" not in copy:
            for code, _name in LANGUAGES:
                texts = copy.get(code) or {}
                if isinstance(texts, dict) and texts.get("tagline"):
                    names[code] = texts["tagline"]
        roles.append({"slug": slug, "names": names})
    present = _languages_in(document)
    languages = [{"code": code, "name": name} for code, name in LANGUAGES if code in present]
    formats = [
        {
            "role": role["slug"],
            "lang": language["code"],
            "label": f"{role['names'].get(language['code']) or role['slug']} · {language['name']}",
        }
        for role in roles
        for language in languages
    ]
    person = document.get("person") or {}
    return {
        "source": source,
        "person": {
            "given_name": person.get("given_name") or "",
            "family_name": person.get("family_name") or "",
        },
        "roles": roles,
        "languages": languages,
        "formats": formats,
    }


def view_document(document: dict, role: str, lang: str) -> dict:
    roles = document.get("roles") or {}
    if role not in roles:
        raise DomainError(f"Unknown CV role {role}.")
    if lang not in {code for code, _name in LANGUAGES}:
        raise DomainError(f"Unknown CV language {lang}.")
    copy = (roles.get(role) or {}).get(lang) or {}
    jobs = []
    skills: list[str] = []
    seen: set[str] = set()
    ordered = sorted(document.get("jobs") or [], key=lambda item: item.get("sort_order", 0))
    for job in ordered:
        translation = (job.get("translations") or {}).get(lang)
        if not isinstance(translation, dict):
            continue
        activities = _activities_for(job, role, lang)
        if not any(item["kind"] != "heading" for item in activities):
            continue
        for name in job.get("skills") or []:
            if name not in seen:
                seen.add(name)
                skills.append(name)
        jobs.append(
            {
                "company": translation.get("company") or "",
                "title": translation.get("title") or "",
                "location": translation.get("location"),
                "sort_order": job.get("sort_order"),
                "start_date": job.get("start_date"),
                "end_date": job.get("end_date"),
                "skills": list(job.get("skills") or []),
                "activities": activities,
            }
        )
    return {
        "role": role,
        "lang": lang,
        "tagline": copy.get("tagline") or role,
        "headline": copy.get("headline") or "",
        "skills": skills,
        "jobs": jobs,
    }


def compile_tex(role: str, lang: str, *, out_root: Path) -> dict:
    document = load_document()
    selected = view_document(document, role, lang)
    out_dir = out_root / role / lang
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = _compile_pdf(
        out_dir,
        tagline=str(selected.get("tagline") or ""),
        headline=str(selected.get("headline") or ""),
        document=document,
        role=role,
        lang=lang,
    )
    return {
        "directory": str(out_dir),
        "root": str(out_dir / "00cv.tex"),
        "pdf": str(pdf),
        **pdf_report(role, lang, out_root=out_root),
    }


def pdf_filename(document: dict, lang: str, role: str) -> str:
    """software_dev_cv_en.pdf from the role and language."""
    position = _position_token(document, role, lang)
    code = _file_token(lang) or "en"
    return f"{position}_cv_{code}.pdf"


def _position_token(document: dict, role: str, lang: str) -> str:
    copy = ((document.get("roles") or {}).get(role) or {}).get(lang) or {}
    tagline = str(copy.get("tagline") or role)
    if "|" in tagline:
        tagline = tagline.split("|")[-1]
    return _file_token(tagline) or _file_token(role) or "position"


def pdf_url(role: str, lang: str, document: dict | None = None) -> str:
    source = document if document is not None else load_document()
    return f"/cv/{role}/{lang}/{pdf_filename(source, lang, role)}"


def pdf_freshness(pdf_mtime: float | None, source_mtime: float | None) -> str:
    if pdf_mtime is None:
        return "missing"
    if source_mtime is None or pdf_mtime >= source_mtime:
        return "current"
    return "stale"


def pdf_report(role: str, lang: str, *, out_root: Path) -> dict:
    path = pdf_path(role, lang, out_root=out_root)
    url = pdf_url(role, lang)
    if not path.is_file():
        return {"pdf_ready": False, "pdf_state": "missing", "pdf_compiled_on": None, "pdf_url": url}
    compiled = path.stat().st_mtime
    sources = [item.stat().st_mtime for item in _pdf_sources() if item.is_file()]
    state = pdf_freshness(compiled, max(sources) if sources else None)
    compiled_on = datetime.fromtimestamp(compiled).date().isoformat()
    return {"pdf_ready": True, "pdf_state": state, "pdf_compiled_on": compiled_on, "pdf_url": url}


def _pdf_sources() -> list[Path]:
    template = template_dir()
    return [
        document_path(),
        toggles_path(),
        template / "00cv.tex",
        template / "01experience.tex",
        template / "02education.tex",
        template / "03projects.tex",
        template / "documentcv.cls",
    ]


def pdf_path(role: str, lang: str, *, out_root: Path, document: dict | None = None) -> Path:
    if not _safe_role(role) or lang not in {code for code, _name in LANGUAGES}:
        raise DomainError("Unknown CV.")
    source = document if document is not None else load_document()
    return out_root / role / lang / pdf_filename(source, lang, role)


def apply_skill_edit(
    document: dict,
    role: str,
    lang: str,
    *,
    scope: str,
    op: str = "",
    name: str = "",
    new_name: str = "",
    sort_order: object = None,
    skills: list | None = None,
) -> dict:
    if scope == "job":
        job = _job_by_order(document, sort_order)
        job["skills"] = _clean_skills(skills or [])
    elif scope == "role":
        kept = _kept_jobs(document, role, lang)
        if op == "add":
            skill = _one_skill(name)
            for job in kept:
                current = list(job.get("skills") or [])
                if skill not in current:
                    current.append(skill)
                job["skills"] = current
        elif op == "remove":
            skill = _one_skill(name)
            for job in kept:
                job["skills"] = [item for item in (job.get("skills") or []) if item != skill]
        elif op == "rename":
            old = _one_skill(name)
            new = _one_skill(new_name)
            for job in kept:
                replaced: list[str] = []
                for item in job.get("skills") or []:
                    value = new if item == old else item
                    if value not in replaced:
                        replaced.append(value)
                job["skills"] = replaced
        else:
            raise DomainError("Unknown skill edit.")
    else:
        raise DomainError("Unknown skill edit.")
    return view_document(document, role, lang)


def write_document(document: dict, path: Path | None = None) -> None:
    target = document_path() if path is None else path
    payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(target)


def _file_token(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return text


def _compile_pdf(
    out_dir: Path,
    *,
    tagline: str,
    headline: str,
    document: dict,
    role: str,
    lang: str,
) -> Path:
    _use_hand_template(
        out_dir,
        tagline=tagline,
        headline=headline,
        document=document,
        role=role,
        lang=lang,
    )
    fonts = db2cv_root() / "template" / "fonts"
    link = out_dir / "fonts"
    if fonts.is_dir() and not link.exists():
        link.symlink_to(fonts, target_is_directory=True)
    engine = shutil.which("xelatex")
    if engine is None:
        raise DomainError("xelatex is not installed, so the CV cannot become a PDF.")
    for _pass in range(2):
        completed = subprocess.run(
            [engine, "-interaction=nonstopmode", "-halt-on-error", "00cv.tex"],
            cwd=out_dir,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if completed.returncode != 0:
            log = (completed.stdout or completed.stderr or "").strip().splitlines()
            tail = "\n".join(log[-12:])
            raise DomainError(f"LaTeX failed to build the PDF.\n{tail}")
    built = out_dir / "00cv.pdf"
    if not built.is_file():
        raise DomainError("LaTeX finished without a PDF.")
    pdf = out_dir / pdf_filename(document, lang, role)
    if pdf != built:
        built.replace(pdf)
    for stale in out_dir.glob("*_cv_*.pdf"):
        if stale != pdf:
            stale.unlink()
    publish_pdf(pdf, role)
    return pdf


def project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def publish_pdf(pdf: Path, role: str, *, root: Path | None = None) -> Path:
    """Copy a compiled CV into <project>/cv/<role>/ so it stays at hand."""
    folder = (root if root is not None else project_root()) / "cv" / role
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / pdf.name
    shutil.copyfile(pdf, target)
    for stale in folder.glob("*_cv_*.pdf"):
        if stale != target:
            stale.unlink()
    return target


def template_dir() -> Path:
    return db2cv_root() / "template"


def template_jobs() -> list[dict]:
    """Jobs as written in template/01experience.tex, including commented items."""
    path = template_dir() / "01experience.tex"
    if not path.is_file():
        return []
    return experience_entries(path.read_text(encoding="utf-8"))


def _use_hand_template(
    out_dir: Path,
    *,
    tagline: str,
    headline: str,
    document: dict,
    role: str,
    lang: str,
) -> None:
    """Copy the hand template, then set the selected role's tagline and headline.

    Descriptions switched off in the form are commented in the experience file.
    Descriptions switched on are restored when the template had commented them.
    A checked description that the template does not contain is inserted in that job,
    including one that follows a commented line.
    """
    source = template_dir()
    root = source / "00cv.tex"
    if not root.is_file():
        raise DomainError(f"CV template not found at {source}.")
    experience = source / "01experience.tex"
    if not experience.is_file():
        raise DomainError("CV template is missing 01experience.tex.")
    switched = _switch_template_items(experience.read_text(encoding="utf-8"), document)
    switched = _append_missing_items(switched, document, role, lang)
    (out_dir / "01experience.tex").write_text(switched, encoding="utf-8")
    for name in ("02education.tex", "03projects.tex", "documentcv.cls"):
        src = source / name
        if not src.is_file():
            raise DomainError(f"CV template is missing {name}.")
        shutil.copyfile(src, out_dir / name)
    person = document.get("person") or {}
    who = " ".join(
        part for part in (str(person.get("given_name") or "").strip(), str(person.get("family_name") or "").strip()) if part
    )
    filled = _fill_template_header(
        root.read_text(encoding="utf-8"),
        tagline=tagline,
        headline=headline,
        person=who,
    )
    (out_dir / "00cv.tex").write_text(filled, encoding="utf-8")


def _fill_template_header(tex: str, *, tagline: str, headline: str, person: str = "") -> str:
    if tagline:
        tex = re.sub(
            r"(?m)^(?!%)([ \t]*\\tagline\{)[^}]*(\})",
            lambda match: f"{match.group(1)}{_tex_escape(tagline)}{match.group(2)}",
            tex,
            count=1,
        )
        tex = re.sub(
            r"(pdftitle=\{)[^}]*(\})",
            lambda match: f"{match.group(1)}{_tex_escape((person + ' - ' if person else '') + 'CV - ' + tagline)}{match.group(2)}",
            tex,
            count=1,
        )
    if headline:
        lines = tex.splitlines(keepends=True)
        start = next(
            (index for index, line in enumerate(lines) if re.match(r"^[ \t]*\\headline\{", line)),
            None,
        )
        if start is not None:
            end = start
            while end < len(lines) and "}" not in lines[end]:
                end += 1
            lines[start : end + 1] = [f"\\headline{{{_tex_escape(headline)}}}\n"]
            tex = "".join(lines)
    return tex


def _tex_escape(text: str) -> str:
    escaped = text.replace("\\", r"\textbackslash{}")
    for src, dst in (
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
    ):
        escaped = escaped.replace(src, dst)
    return escaped


def _education_like_template(source: str) -> str:
    title = source.split("\n", 1)[0]
    entries = []
    pattern = re.compile(
        r"\\scholarshipentry\{([^}]*)\}\s*\{\\textbf\{([^}]*)\}(?:,\s*([^}]*))?\}"
    )
    for period, name, detail in pattern.findall(source):
        period = re.sub(r"(?<!-)-(?!-)", "--", period)
        place = (detail or "").strip()
        if "," in place:
            school, _, country = place.rpartition(",")
            place = f"{school.strip()} · {country.strip()}"
        entries.append(
            "  \\educationentry\n"
            f"    {{{period}}}\n"
            f"    {{{name}}}\n"
            f"    {{{place}}}\n"
        )
    body = "\n".join(entries)
    return f"{title}\n\\begin{{education}}\n{body}\\end{{education}}\n"


def _projects_like_template(source: str) -> str:
    head, _, rest = source.partition(r"\begin{projects}")
    body, _, tail = rest.partition(r"\end{projects}")
    rendered = []
    for chunk in body.split(r"\project"):
        if not chunk.strip():
            continue
        groups = _brace_groups(chunk)
        if len(groups) < 5:
            continue
        name, year, links, description, skills = groups[:5]
        rendered.append(
            "  \\project\n"
            f"\t{{{name}}}\n"
            f"\t{{{links}}}\n"
            f"\t{{{year}}}\n"
            f"\t{{{description}}}\n"
            f"\t{{{skills}}}\n"
        )
    ending = tail if tail.endswith("\n") else "\n"
    return f"{head}\\begin{{projects}}\n\n" + "\n".join(rendered) + "\\end{projects}" + ending


def _brace_groups(text: str) -> list[str]:
    groups: list[str] = []
    index = 0
    while index < len(text):
        if text[index] != "{":
            index += 1
            continue
        depth = 0
        start = index
        while index < len(text):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    groups.append(text[start + 1 : index])
                    index += 1
                    break
            index += 1
        else:
            break
    return groups


_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}


def experience_skills(tex: str) -> list[tuple[str, list[str]]]:
    """Skill lists from an experience file, in job order.

    A commented line is not a skill list. Names inside a skill group are kept
    whether or not a nearby bullet is commented out.
    """
    found: list[tuple[str, list[str]]] = []
    for chunk in tex.split(r"\experience")[1:]:
        groups = _brace_groups(_without_comment_lines(chunk))
        start = next((group.strip() for group in groups if group.strip()), "")
        parts = start.split()
        if len(parts) < 2 or parts[0] not in _MONTHS:
            continue
        year = int(parts[1])
        if year < 100:
            year += 2000
        month = f"{year:04d}-{_MONTHS[parts[0]]:02d}"
        skills_group = ""
        for group in reversed(groups):
            if "\\" not in group and "\n" not in group and "," in group:
                skills_group = group
                break
        skills = [part.strip() for part in skills_group.split(",") if part.strip()]
        if skills:
            found.append((month, skills))
    return found


def merge_template_skills(current: list[str], template: list[str]) -> tuple[list[str], list[str]]:
    """Template order first. Names that are not in the template stay, switched off."""
    extras = [name for name in current if name not in template]
    return [*template, *extras], extras


def toggles_path() -> Path:
    return Path(__file__).resolve().parents[2] / ".dev" / "cv-skill-toggles.json"


def load_toggles(path: Path | None = None) -> dict[str, list[str]]:
    target = toggles_path() if path is None else path
    if not target.is_file():
        return {}
    payload = json.loads(target.read_text(encoding="utf-8"))
    jobs = payload.get("jobs") or {}
    return {str(key): [str(name) for name in names] for key, names in jobs.items()}


def save_toggles(toggles: dict[str, list[str]], path: Path | None = None) -> None:
    target = toggles_path() if path is None else path
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"jobs": toggles}, indent=2, ensure_ascii=False) + "\n"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(target)


def set_skill_enabled(toggles: dict[str, list[str]], orders: list, name: str, enabled: bool) -> None:
    skill = _one_skill(name)
    for order in orders:
        key = str(order)
        current = [item for item in toggles.get(key, []) if item != skill]
        if not enabled:
            current.append(skill)
        if current:
            toggles[key] = current
        else:
            toggles.pop(key, None)


def retarget_toggles(
    toggles: dict[str, list[str]],
    *,
    remove: str = "",
    rename: tuple[str, str] | None = None,
    keep: dict[str, list[str]] | None = None,
) -> None:
    for key in list(toggles):
        names = []
        allowed = None if keep is None or key not in keep else set(keep[key])
        for item in toggles[key]:
            if remove and item == remove:
                continue
            if rename and item == rename[0]:
                item = rename[1]
            if allowed is not None and item not in allowed:
                continue
            if item not in names:
                names.append(item)
        if names:
            toggles[key] = names
        else:
            toggles.pop(key, None)


def annotate_skills(view: dict, toggles: dict[str, list[str]]) -> dict:
    for job in view["jobs"]:
        disabled = set(toggles.get(str(job["sort_order"]), []))
        job["skills"] = [
            {"name": name, "enabled": name not in disabled} for name in job["skills"]
        ]
    holders: dict[str, list[bool]] = {}
    order: list[str] = []
    for job in view["jobs"]:
        for skill in job["skills"]:
            if skill["name"] not in holders:
                order.append(skill["name"])
                holders[skill["name"]] = []
            holders[skill["name"]].append(bool(skill["enabled"]))
    view["skills"] = [{"name": name, "enabled": all(holders[name])} for name in order]
    return view


def _without_comment_lines(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("%"))


def _plain_arg(text: str) -> str:
    return text.replace(r"\&", "&").replace(r"\%", "%").replace(r"\_", "_").strip()


def experience_entries(tex: str) -> list[dict]:
    """One record per \\experience in the hand template."""
    entries: list[dict] = []
    for index, chunk in enumerate(tex.split(r"\experience")[1:]):
        groups = _brace_groups(_without_comment_lines(chunk))
        if len(groups) < 6:
            continue
        start, title, company, location, end = (_plain_arg(group) for group in groups[:5])
        skills = [part.strip() for part in groups[6].split(",") if part.strip()] if len(groups) > 6 else []
        activities = []
        for item_index, item in enumerate(_items_in_experience(chunk)):
            activities.append(
                {
                    "index": item_index,
                    "kind": "bullet",
                    "body": item["text"],
                    "skills": [],
                    "enabled": not item["commented"],
                }
            )
        entries.append(
            {
                "sort_order": index,
                "title": title,
                "company": company,
                "location": location,
                "start_date": start,
                "end_date": None if end == "present" else end,
                "skills": skills,
                "activities": activities,
            }
        )
    return entries


def experience_activities(tex: str) -> list[tuple[str, list[dict]]]:
    """Activity descriptions from an experience file, including commented items."""
    found: list[tuple[str, list[dict]]] = []
    for chunk in tex.split(r"\experience")[1:]:
        month = _chunk_month(chunk)
        if month:
            found.append((month, _items_in_experience(chunk)))
    return found


def _chunk_month(chunk: str) -> str:
    groups = _brace_groups(_without_comment_lines(chunk))
    start = next((group.strip() for group in groups if group.strip()), "")
    parts = start.split()
    if len(parts) < 2 or parts[0] not in _MONTHS:
        return ""
    year = int(parts[1])
    if year < 100:
        year += 2000
    return f"{year:04d}-{_MONTHS[parts[0]]:02d}"


def _append_missing_items(tex: str, document: dict, role: str, lang: str) -> str:
    """Insert checked descriptions that the hand template does not already list."""
    pieces = tex.split(r"\experience")
    if len(pieces) == 1:
        return tex
    rebuilt = [pieces[0]]
    for chunk in pieces[1:]:
        rebuilt.append(_append_to_experience(chunk, document, role, lang))
    return r"\experience".join(rebuilt)


def _append_to_experience(chunk: str, document: dict, role: str, lang: str) -> str:
    month = _chunk_month(chunk)
    if not month:
        return chunk
    present = {_description_key(item["text"]) for item in _items_in_experience(chunk)}
    missing: list[str] = []
    skills: list[str] = []
    for job in document.get("jobs") or []:
        if str(job.get("start_date") or "")[:7] != month:
            continue
        for activity in job.get("activities") or []:
            if activity.get("enabled", True) is False:
                continue
            body = _activity_body(activity, role, lang)
            if not body:
                continue
            for name in _activity_skill_names(activity):
                if name not in skills:
                    skills.append(name)
            key = _description_key(body)
            if not key or any(_same_description(key, prior) for prior in present):
                continue
            missing.append(body)
            present.add(key)
    if missing:
        marker = r"\end{itemize}"
        at = chunk.find(marker)
        if at >= 0:
            inserted = "\n".join(f"            \\item {_tex_escape(body)}" for body in missing) + "\n"
            chunk = chunk[:at] + inserted + chunk[at:]
    return _merge_skill_group(chunk, skills)


def _merge_skill_group(chunk: str, skills: list[str]) -> str:
    if not skills:
        return chunk
    span = _brace_span(chunk, 6)
    if span is None:
        return chunk
    start, end = span
    current = [part.strip() for part in chunk[start:end].split(",") if part.strip()]
    known = {name.casefold() for name in current}
    added = [_tex_escape(name) for name in skills if name.casefold() not in known]
    if not added:
        return chunk
    return chunk[:start] + ", ".join([*current, *added]) + chunk[end:]


def _brace_span(text: str, which: int) -> tuple[int, int] | None:
    """Content bounds of the which-th brace group, ignoring LaTeX comments."""
    index = 0
    found = 0
    while index < len(text):
        if _comment_marker(text, index):
            newline = text.find("\n", index)
            index = len(text) if newline < 0 else newline + 1
            continue
        if text[index] != "{":
            index += 1
            continue
        depth = 0
        start = index
        while index < len(text):
            if _comment_marker(text, index):
                newline = text.find("\n", index)
                index = len(text) if newline < 0 else newline + 1
                continue
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    if found == which:
                        return start + 1, index
                    found += 1
                    index += 1
                    break
            index += 1
        else:
            break
    return None


def _comment_marker(text: str, index: int) -> bool:
    return text[index] == "%" and (index == 0 or text[index - 1] != "\\")


def _activity_body(activity: dict, role: str, lang: str) -> str:
    by_lang = (activity.get("texts") or {}).get(role)
    if isinstance(by_lang, dict):
        return str(by_lang.get(lang) or "").strip()
    if isinstance(by_lang, str):
        return by_lang.strip()
    return ""


def import_experience_activities(document: dict, tex: str) -> int:
    """Add template descriptions that are not already on the job.

    Commented items are kept and start switched off. Nothing is added to the
    skill list. A description is attached to a skill already on that job when
    the name appears in the text.
    """
    by_month = {month: items for month, items in experience_activities(tex)}
    added = 0
    for job in document.get("jobs") or []:
        items = by_month.get(str(job.get("start_date") or "")[:7])
        if not items:
            continue
        roles = _roles_on(job)
        existing = _existing_descriptions(job)
        for item in items:
            key = _description_key(item["text"])
            if not key or any(key[:48] in prior or prior[:48] in key for prior in existing):
                continue
            attached = _matching_skills(item["text"], job.get("skills") or [])
            texts = {role: {"en": item["text"]} for role in roles}
            created = {
                "texts": texts,
                "enabled": not item["commented"],
            }
            if attached:
                created["skills"] = attached
            job.setdefault("activities", []).append(created)
            existing.add(key)
            added += 1
    return added


def apply_activity_edit(
    document: dict,
    role: str,
    lang: str,
    *,
    sort_order: object,
    op: str,
    index: object = None,
    body: str = "",
    skill: str = "",
    skills: list | None = None,
) -> dict:
    job = _job_by_order(document, sort_order)
    activities = job.setdefault("activities", [])
    if op == "add":
        text = " ".join(str(body).split())
        if not text:
            raise DomainError("Write the description first.")
        if len(text) > 600:
            raise DomainError("Keep the description under 600 characters.")
        attached = _new_description_skills(skills if skills else [skill])
        if not attached:
            raise DomainError("Attach the description to a skill on this job.")
        current = [str(name) for name in (job.get("skills") or [])]
        for name in attached:
            if name not in current:
                current.append(name)
        job["skills"] = current
        activities.append(
            {
                "texts": {role: {lang: text}},
                "skills": attached,
                "enabled": True,
            }
        )
    elif op in {"enable", "disable", "attach"}:
        activity = _activity_at(activities, index)
        if op == "attach":
            attached = _skills_on_job(job, skills if skills is not None else [skill])
            _set_activity_skills(activity, attached)
        else:
            activity["enabled"] = op == "enable"
    else:
        raise DomainError("Unknown activity edit.")
    return view_document(document, role, lang)


def omit_disabled_activities(document: dict) -> None:
    for job in document.get("jobs") or []:
        job["activities"] = [
            activity
            for activity in job.get("activities") or []
            if activity.get("enabled", True) is not False
        ]


def _switch_template_items(tex: str, document: dict) -> str:
    """Comment or restore \\item lines so the PDF matches the description switches."""
    off, on = _activity_text_keys(document)
    lines = tex.splitlines(keepends=True)
    output: list[str] = []
    index = 0
    while index < len(lines):
        if not _is_item_line(lines[index]):
            output.append(lines[index])
            index += 1
            continue
        block = [lines[index]]
        index += 1
        while index < len(lines) and not _ends_item_block(lines[index]):
            block.append(lines[index])
            index += 1
        parsed = _items_in_experience("".join(block))
        key = _description_key(parsed[0]["text"]) if parsed else ""
        state = _switch_for(key, off, on)
        if state == "off":
            block = [_comment_line(line) for line in block]
        elif state == "on":
            block = [_uncomment_line(line) for line in block]
        output.extend(block)
    return "".join(output)


def _activity_text_keys(document: dict) -> tuple[set[str], set[str]]:
    off: set[str] = set()
    on: set[str] = set()
    for job in document.get("jobs") or []:
        for activity in job.get("activities") or []:
            keys = {
                _description_key(value)
                for value in _activity_bodies(activity)
                if _description_key(value)
            }
            target = off if activity.get("enabled", True) is False else on
            target.update(keys)
    return off, on


def _activity_bodies(activity: dict) -> list[str]:
    bodies: list[str] = []
    for langs in (activity.get("texts") or {}).values():
        if isinstance(langs, dict):
            bodies.extend(str(value) for value in langs.values())
        elif isinstance(langs, str):
            bodies.append(langs)
    return bodies


def _switch_for(key: str, off: set[str], on: set[str]) -> str | None:
    if key and any(_same_description(key, item) for item in off):
        return "off"
    if key and any(_same_description(key, item) for item in on):
        return "on"
    return None


def _same_description(left: str, right: str) -> bool:
    if left == right:
        return True
    return len(left) >= 24 and len(right) >= 24 and (left[:48] in right or right[:48] in left)


def _is_item_line(line: str) -> bool:
    return re.match(r"^\s*%?\\item\b", line) is not None


def _ends_item_block(line: str) -> bool:
    stripped = line.strip()
    return _is_item_line(line) or stripped.startswith("\\") or stripped.startswith("}")


def _comment_line(line: str) -> str:
    if not line.strip() or re.match(r"^\s*%", line):
        return line
    return re.sub(r"^(\s*)", r"\1%", line, count=1)


def _uncomment_line(line: str) -> str:
    return re.sub(r"^(\s*)%", r"\1", line, count=1)


def _items_in_experience(chunk: str) -> list[dict]:
    items: list[dict] = []
    current: dict | None = None
    for line in chunk.splitlines():
        match = re.match(r"^\s*(%?)\\item\s*(.*)$", line)
        if match:
            if current:
                items.append(current)
            current = {"commented": bool(match.group(1)), "text": match.group(2).strip()}
            continue
        if current is None:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("%") or stripped.startswith("\\"):
            continue
        if stripped.startswith("}"):
            items.append(current)
            current = None
            continue
        current["text"] = f"{current['text']} {stripped}".strip()
    if current:
        items.append(current)
    for item in items:
        item["text"] = _plain_tex(item["text"])
    return [item for item in items if item["text"]]


def _plain_tex(text: str) -> str:
    text = text.replace(r"\%", "%").replace(r"\&", "&").replace(r"\_", "_")
    text = re.sub(r"\\textbf\{([^}]*)\}", r"\1", text)
    text = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", text)
    text = text.rstrip("}").strip()
    return " ".join(text.split())


def _description_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _existing_descriptions(job: dict) -> set[str]:
    found: set[str] = set()
    for activity in job.get("activities") or []:
        for langs in (activity.get("texts") or {}).values():
            if isinstance(langs, dict):
                for value in langs.values():
                    key = _description_key(str(value))
                    if key:
                        found.add(key)
            elif isinstance(langs, str):
                key = _description_key(langs)
                if key:
                    found.add(key)
    return found


def _roles_on(job: dict) -> list[str]:
    roles: list[str] = []
    for activity in job.get("activities") or []:
        for role in activity.get("texts") or {}:
            if role not in roles:
                roles.append(role)
    return roles or ["python_web_developer"]


def _matching_skills(text: str, skills: list[str]) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    pieces: set[str] = set()
    for start, _token in enumerate(tokens):
        piece = ""
        for token in tokens[start : start + 3]:
            piece += token
            pieces.add(piece)
    matches = []
    for name in skills:
        key = re.sub(r"[^a-z0-9]", "", str(name).lower())
        if len(key) < 3 or str(name) in matches:
            continue
        if key in pieces or any(len(token) > len(key) and key in token for token in tokens):
            matches.append(str(name))
    return matches


def _matching_skill(text: str, skills: list[str]) -> str | None:
    matches = _matching_skills(text, skills)
    if not matches:
        return None
    return max(matches, key=len)


def _activity_skill_names(activity: dict) -> list[str]:
    names = activity.get("skills")
    found: list[str] = []
    if isinstance(names, list):
        for name in names:
            text = " ".join(str(name).split())
            if text and text not in found:
                found.append(text)
    elif isinstance(names, str) and names.strip():
        found.append(names.strip())
    single = activity.get("skill")
    if isinstance(single, str) and single.strip() and single.strip() not in found:
        found.append(single.strip())
    return found


def _set_activity_skills(activity: dict, names: list[str]) -> None:
    if names:
        activity["skills"] = names
    else:
        activity.pop("skills", None)
    activity.pop("skill", None)


def _new_description_skills(requested: list | None) -> list[str]:
    chosen: list[str] = []
    for name in requested or []:
        text = " ".join(str(name).split())
        if not text:
            continue
        skill = _one_skill(text)
        if skill not in chosen:
            chosen.append(skill)
    return chosen


def _skills_on_job(job: dict, requested: list | None) -> list[str]:
    allowed = [str(name) for name in (job.get("skills") or [])]
    chosen: list[str] = []
    for name in requested or []:
        text = " ".join(str(name).split())
        if not text:
            continue
        if text not in allowed:
            raise DomainError("Attach the description to a skill on this job.")
        if text not in chosen:
            chosen.append(text)
    return chosen


def _activity_at(activities: list, index: object) -> dict:
    try:
        target = int(index)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise DomainError("Choose a description first.") from exc
    if target < 0 or target >= len(activities):
        raise DomainError("That description is not on this job.")
    return activities[target]


def omit_disabled_skills(document: dict, toggles: dict[str, list[str]]) -> None:
    for job in document.get("jobs") or []:
        disabled = set(toggles.get(str(job.get("sort_order")), []))
        job["skills"] = [name for name in job.get("skills") or [] if name not in disabled]


def _kept_jobs(document: dict, role: str, lang: str) -> list[dict]:
    view_document(document, role, lang)
    ordered = sorted(document.get("jobs") or [], key=lambda item: item.get("sort_order", 0))
    kept = []
    for job in ordered:
        translation = (job.get("translations") or {}).get(lang)
        if not isinstance(translation, dict):
            continue
        activities = _activities_for(job, role, lang)
        if any(item["kind"] != "heading" for item in activities):
            kept.append(job)
    return kept


def _job_by_order(document: dict, sort_order: object) -> dict:
    try:
        target = int(sort_order)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise DomainError("Choose a job before editing its skills.") from exc
    for job in document.get("jobs") or []:
        if job.get("sort_order") == target:
            return job
    raise DomainError("That job is not in the CV.")


def _clean_skills(skills: list) -> list[str]:
    cleaned: list[str] = []
    for name in skills:
        text = _one_skill(str(name))
        if text not in cleaned:
            cleaned.append(text)
    return cleaned


def _one_skill(name: str) -> str:
    text = " ".join(str(name).split())
    if not text:
        raise DomainError("A skill needs a name.")
    if len(text) > 80:
        raise DomainError("Skill names stay under 80 characters.")
    return text


def _safe_role(role: str) -> bool:
    return bool(role) and role.replace("_", "").isalnum() and role.islower()


def _activities_for(job: dict, role: str, lang: str) -> list[dict]:
    kept: list[dict] = []
    for index, activity in enumerate(job.get("activities") or []):
        texts = activity.get("texts") or {}
        by_lang = texts.get(role)
        body = ""
        if isinstance(by_lang, dict):
            body = str(by_lang.get(lang) or "").strip()
        elif isinstance(by_lang, str):
            body = by_lang.strip()
        if not body:
            continue
        kept.append(
            {
                "index": index,
                "kind": activity.get("kind") or "bullet",
                "body": body,
                "skills": _activity_skill_names(activity),
                "enabled": activity.get("enabled", True) is not False,
            }
        )
    return _drop_empty_headings(kept)


def _drop_empty_headings(activities: list[dict]) -> list[dict]:
    result: list[dict] = []
    pending: list[dict] = []
    for activity in activities:
        if activity["kind"] == "heading":
            pending.append(activity)
            continue
        result.extend(pending)
        pending.clear()
        result.append(activity)
    return result


def _languages_in(document: dict) -> set[str]:
    found: set[str] = set()
    for copy in (document.get("roles") or {}).values():
        if isinstance(copy, dict):
            found.update(code for code, _name in LANGUAGES if code in copy)
    return found or {"en"}
