"""CV output templates.

The CV document stays the same. A renderer turns that document into a file.
LaTeX is the renderer in use. Word and a PDF library can be added beside it
without changing the CV form.
"""

from __future__ import annotations

from pathlib import Path

from jobtracker.cv import compile_tex
from jobtracker.domain import DomainError

RENDERERS: tuple[dict, ...] = (
    {
        "id": "latex",
        "name": "LaTeX",
        "kind": "latex",
        "ready": True,
        "detail": "Builds the PDF with the LaTeX template and xelatex.",
    },
    {
        "id": "word",
        "name": "Word",
        "kind": "word",
        "ready": False,
        "detail": "A Word template can be connected here later.",
    },
    {
        "id": "pdf",
        "name": "PDF library",
        "kind": "pdf",
        "ready": False,
        "detail": "A PDF library can be connected here later.",
    },
)


def renderer(template_id: str) -> dict:
    for item in RENDERERS:
        if item["id"] == template_id:
            return item
    raise DomainError("Unknown template.")


def catalog(selected: str) -> dict:
    current = selected if any(item["id"] == selected and item["ready"] for item in RENDERERS) else "latex"
    return {
        "selected": current,
        "templates": [{**item, "selected": item["id"] == current} for item in RENDERERS],
    }


def compile_cv(role: str, lang: str, *, out_root: Path, template_id: str) -> dict:
    chosen = renderer(template_id if template_id else "latex")
    if not chosen["ready"]:
        raise DomainError(f"{chosen['name']} is not connected yet.")
    if chosen["id"] == "latex":
        result = compile_tex(role, lang, out_root=out_root)
        result["template"] = "latex"
        return result
    raise DomainError(f"{chosen['name']} is not connected yet.")


def compile_letter(
    lang: str,
    *,
    document: dict,
    person: dict,
    out_root: Path,
    publish: Path,
    template_id: str,
    publish_generic: bool = True,
) -> dict:
    from jobtracker.letter import compile_letter_tex

    chosen = renderer(template_id if template_id else "latex")
    if not chosen["ready"]:
        raise DomainError(f"{chosen['name']} is not connected yet.")
    if chosen["id"] == "latex":
        result = compile_letter_tex(
            lang,
            document=document,
            person=person,
            out_root=out_root,
            publish=publish,
            publish_generic=publish_generic,
        )
        result["template"] = "latex"
        return result
    raise DomainError(f"{chosen['name']} is not connected yet.")
