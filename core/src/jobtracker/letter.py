"""Cover letter for the active person.

The letter is stored beside the database. LaTeX uses letter.tex and
lettercv.cls from the db2cv template folder. The CV document is not changed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path

from jobtracker.cv import (
    LANGUAGES,
    _tex_escape,
    _tex_rich,
    _file_token,
    db2cv_root,
    pdf_freshness,
    project_root,
)
from jobtracker.domain import DomainError

LETTER_FILE = "cover_letter"
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def blank_letter() -> dict:
    return {
        "languages": {
            code: {"recipient": "", "dated_on": "", "body": ""}
            for code, _name in LANGUAGES
        }
    }


def load_letter(path: Path) -> dict:
    if not path.is_file():
        return blank_letter()
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise DomainError("The cover letter must be a JSON object.")
    languages = document.get("languages")
    if not isinstance(languages, dict):
        document["languages"] = blank_letter()["languages"]
    return document


def write_letter(document: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def hand_letter() -> dict:
    """Read the cover letter already written beside the CV template."""
    path = db2cv_root() / "template" / "letter.tex"
    if not path.is_file():
        return {"recipient": "", "dated_on": "", "body": "", "location": ""}
    return parse_hand_letter(path.read_text(encoding="utf-8"))


def parse_hand_letter(text: str) -> dict:
    recipient = _command(text, "recipient")
    location = _command(text, "location")
    match = re.search(r"\\recipient\{[^}]*\}", text)
    start = match.end() if match else 0
    ends = [index for index in (text.find(r"\vspace", start), text.find(r"\end{document}", start)) if index >= 0]
    body = text[start : min(ends) if ends else len(text)]
    body = re.sub(r"\\textbf\{([^}]*)\}", r"**\1**", body)
    body = re.sub(r"\\textit\{([^}]*)\}", r"*\1*", body)
    paragraphs = [" ".join(chunk.split()) for chunk in re.split(r"\n\s*\n", body)]
    return {
        "recipient": recipient,
        "dated_on": "",
        "body": "\n\n".join(part for part in paragraphs if part),
        "location": location,
    }


def seeded_letter() -> dict:
    document = blank_letter()
    hand = hand_letter()
    document["languages"]["en"] = {
        "recipient": hand["recipient"],
        "dated_on": hand["dated_on"],
        "body": hand["body"],
    }
    return document


def today_letter_date(today: date | None = None) -> str:
    """Letter date in the same form as the template's \\today."""
    current = today or date.today()
    return f"{_MONTHS[current.month - 1]} {current.day}, {current.year}"


def view_letter(document: dict, lang: str, *, candidate: str) -> dict:
    _require_lang(lang)
    copy = _copy(document, lang)
    return {
        "candidate": candidate,
        "lang": lang,
        "languages": [{"code": code, "name": name} for code, name in LANGUAGES],
        "recipient": copy["recipient"],
        "dated_on": copy["dated_on"] or today_letter_date(),
        "body": copy["body"],
    }


def apply_letter_edit(document: dict, lang: str, *, recipient: str, dated_on: str, body: str) -> dict:
    _require_lang(lang)
    languages = document.setdefault("languages", {})
    languages[lang] = {
        "recipient": _line(recipient, "recipient", 160),
        "dated_on": _line(dated_on, "date", 40),
        "body": _body(body),
    }
    return languages[lang]


def letter_filename(lang: str) -> str:
    _require_lang(lang)
    return f"{LETTER_FILE}_{lang}.pdf"


def named_letter_filename(company: str, person: dict) -> str:
    """cl_company_name_lastname.pdf from the recipient and this person."""
    company_token = _file_token(company) or "company"
    name = " ".join(
        part
        for part in (str(person.get("given_name") or "").strip(), str(person.get("family_name") or "").strip())
        if part
    )
    return f"cl_{company_token}_{_file_token(name) or 'name'}.pdf"


def letter_url(lang: str) -> str:
    return f"/letter/{lang}/{letter_filename(lang)}"


def letter_path(lang: str, *, out_root: Path) -> Path:
    return out_root / lang / letter_filename(lang)


def letter_report(lang: str, *, out_root: Path, sources: list[Path]) -> dict:
    path = letter_path(lang, out_root=out_root)
    url = letter_url(lang)
    if not path.is_file():
        return {"pdf_ready": False, "pdf_state": "missing", "pdf_compiled_on": None, "pdf_url": url}
    compiled = path.stat().st_mtime
    stamps = [item.stat().st_mtime for item in sources if item.is_file()]
    state = pdf_freshness(compiled, max(stamps) if stamps else None)
    compiled_on = datetime.fromtimestamp(compiled).date().isoformat()
    return {"pdf_ready": True, "pdf_state": state, "pdf_compiled_on": compiled_on, "pdf_url": url}


def letter_tex(copy: dict, *, person: dict) -> str:
    """Build letter.tex from the saved cover letter and this person's contact."""
    who = " ".join(
        part
        for part in (str(person.get("given_name") or "").strip(), str(person.get("family_name") or "").strip())
        if part
    )
    location = str(person.get("address") or "").strip()
    dated = str(copy.get("dated_on") or "").strip()
    recipient = str(copy.get("recipient") or "").strip()
    lines = [
        r"\documentclass{lettercv}",
        "",
        rf"\name{{{_tex_escape(who)}}}",
        rf"\location{{{_tex_escape(location)}}}",
        rf"\email{{{_tex_escape(str(person.get('email') or ''))}}}",
        rf"\phone{{{_tex_escape(str(person.get('phone') or ''))}}}",
        "",
        r"\begin{document}",
        "",
        r"\makeletterheader",
        "",
        rf"\letterdate{{{_tex_escape(dated) if dated else r'\today'}}}",
        "",
        rf"\recipient{{{_tex_escape(recipient)}}}",
        "",
    ]
    lines.extend(_paragraphs(str(copy.get("body") or "")))
    lines.extend([r"\vspace{1em}", "", rf"\textbf{{{_tex_escape(who)}}}", "", r"\end{document}", ""])
    return "\n".join(lines)


def compile_hand_letter(
    lang: str,
    *,
    out_root: Path,
    publish: Path,
    company: str,
    person: dict,
) -> dict:
    """Compile the cover letter already written beside the CV template."""
    _require_lang(lang)
    source = db2cv_root() / "template" / "letter.tex"
    if lang != "en" or not source.is_file():
        raise DomainError("Write the cover letter first.")
    out_dir = _prepare_letter_dir(out_root / lang)
    shutil.copyfile(source, out_dir / "letter.tex")
    return _run_letter(out_dir, lang, publish, company=company, person=person)


def compile_letter_tex(
    lang: str,
    *,
    document: dict,
    person: dict,
    out_root: Path,
    publish: Path,
    publish_generic: bool = True,
) -> dict:
    _require_lang(lang)
    copy = _copy(document, lang)
    if not copy["body"].strip():
        raise DomainError("Write the cover letter first.")
    if not copy["recipient"].strip():
        raise DomainError("Write the recipient first.")
    out_dir = _prepare_letter_dir(out_root / lang)
    (out_dir / "letter.tex").write_text(letter_tex(copy, person=person), encoding="utf-8")
    return _run_letter(
        out_dir,
        lang,
        publish,
        company=copy["recipient"],
        person=person,
        publish_generic=publish_generic,
    )


def _prepare_letter_dir(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    source = db2cv_root() / "template"
    cls = source / "lettercv.cls"
    if not cls.is_file():
        raise DomainError("Letter template is missing lettercv.cls.")
    shutil.copyfile(cls, out_dir / "lettercv.cls")
    fonts = source / "fonts"
    link = out_dir / "fonts"
    if fonts.is_dir() and not link.exists():
        link.symlink_to(fonts, target_is_directory=True)
    return out_dir


def _run_letter(
    out_dir: Path,
    lang: str,
    publish: Path,
    *,
    company: str,
    person: dict,
    publish_generic: bool = True,
) -> dict:
    engine = shutil.which("xelatex")
    if engine is None:
        raise DomainError("xelatex is not installed, so the letter cannot become a PDF.")
    completed = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "letter.tex"],
        cwd=out_dir,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        log = (completed.stdout or completed.stderr or "").strip().splitlines()
        tail = "\n".join(log[-12:])
        raise DomainError(f"LaTeX failed to build the letter.\n{tail}")
    built = out_dir / "letter.pdf"
    if not built.is_file():
        raise DomainError("LaTeX finished without a letter PDF.")
    pdf = out_dir / letter_filename(lang)
    if pdf != built:
        built.replace(pdf)
    named = out_dir / named_letter_filename(company, person)
    shutil.copyfile(pdf, named)
    publish.mkdir(parents=True, exist_ok=True)
    if publish_generic:
        shutil.copyfile(pdf, publish / pdf.name)
    shutil.copyfile(pdf, publish / named.name)
    return {"directory": str(out_dir), "pdf": str(pdf), "copy": str(publish / named.name)}


def letter_sources(document_path: Path) -> list[Path]:
    template = db2cv_root() / "template"
    return [document_path, template / "letter.tex", template / "lettercv.cls"]


def default_publish_root() -> Path:
    return project_root() / "documents"


def written_letters(document: dict) -> list[dict]:
    """Languages whose cover letter has a recipient or a body."""
    found = []
    for code, name in LANGUAGES:
        copy = _copy(document, code)
        if not (copy["recipient"].strip() or copy["body"].strip()):
            continue
        found.append({"lang": code, "name": name, "recipient": copy["recipient"]})
    return found


def _copy(document: dict, lang: str) -> dict:
    languages = document.get("languages") if isinstance(document.get("languages"), dict) else {}
    raw = languages.get(lang) if isinstance(languages.get(lang), dict) else {}
    return {
        "recipient": str(raw.get("recipient") or ""),
        "dated_on": str(raw.get("dated_on") or ""),
        "body": str(raw.get("body") or ""),
    }


def _command(text: str, name: str) -> str:
    match = re.search(rf"\\{name}\{{([^}}]*)\}}", text)
    return match.group(1).strip() if match else ""


def _require_lang(lang: str) -> None:
    if lang not in {code for code, _name in LANGUAGES}:
        raise DomainError("Choose a language.")


def _line(value: str, label: str, limit: int) -> str:
    text = " ".join(str(value).split())
    if len(text) > limit:
        raise DomainError(f"Keep the {label} under {limit} characters.")
    return text


def _body(value: str) -> str:
    text = str(value).replace("\r\n", "\n").strip()
    if len(text) > 4000:
        raise DomainError("Keep the cover letter under 4000 characters.")
    return text


def _paragraphs(body: str) -> list[str]:
    chunks = [chunk.strip() for chunk in body.split("\n\n")]
    lines: list[str] = []
    for chunk in chunks:
        if not chunk:
            continue
        flat = " ".join(chunk.split())
        lines.append(_tex_rich(flat))
        lines.append("")
    return lines
