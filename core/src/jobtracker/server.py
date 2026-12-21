"""Transports over the application services.

stdout is reserved for newline-delimited JSON. Logs go to stderr.
The HTTP adapter binds to localhost only and exists so a browser dev server
or a future web client can call the same methods as the desktop shell.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jobtracker.csv_import import import_csv
from jobtracker.domain import DomainError, NotFoundError
from jobtracker.repository import Database
from jobtracker.services import (
    Context,
    delete_application,
    delete_event,
    get_application,
    list_applications,
    meta,
    ping,
    save_application,
    save_event,
    summary,
    cv_catalog,
    cv_compile,
    cv_export,
    cv_pdf_file,
    cv_save_activity,
    cv_save_copy,
    cv_save_education,
    cv_save_skills,
    cv_view,
    create_user,
    delete_user,
    letter_compile,
    letter_pdf_file,
    letter_save,
    letter_view,
    set_letter_link,
    list_templates,
    list_users,
    prepare_people,
    select_template,
    save_user,
    select_user,
)

METHODS = {
    "ping": ping,
    "meta": meta,
    "summary": summary,
    "list_applications": list_applications,
    "get_application": get_application,
    "save_application": save_application,
    "delete_application": delete_application,
    "save_event": save_event,
    "delete_event": delete_event,
    "import_csv": import_csv,
    "cv_catalog": cv_catalog,
    "cv_view": cv_view,
    "cv_compile": cv_compile,
    "cv_export": cv_export,
    "cv_save_skills": cv_save_skills,
    "cv_save_activity": cv_save_activity,
    "cv_save_copy": cv_save_copy,
    "cv_save_education": cv_save_education,
    "list_users": list_users,
    "create_user": create_user,
    "save_user": save_user,
    "select_user": select_user,
    "delete_user": delete_user,
    "list_templates": list_templates,
    "select_template": select_template,
    "letter_view": letter_view,
    "letter_save": letter_save,
    "letter_compile": letter_compile,
    "set_letter_link": set_letter_link,
}


def handle_request(ctx: Context, message: object) -> dict:
    if not isinstance(message, dict):
        return _error(None, "validation", "Request must be a JSON object.")
    request_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}
    if not isinstance(method, str) or method not in METHODS:
        return _error(request_id, "not_found", "Unknown method.")
    if not isinstance(params, dict):
        return _error(request_id, "validation", "Params must be an object.")
    try:
        result = METHODS[method](ctx, params)
    except NotFoundError as exc:
        return _error(request_id, "not_found", str(exc))
    except DomainError as exc:
        return _error(request_id, "validation", str(exc))
    except Exception as exc:  # noqa: BLE001 - boundary translates unexpected failures
        return _error(request_id, "internal", str(exc))
    return {"id": request_id, "ok": True, "result": result}


def serve_stdio(ctx: Context) -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = _error(None, "validation", "Request was not valid JSON.")
        else:
            response = handle_request(ctx, message)
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


def serve_http(ctx: Context, host: str, port: int) -> None:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("The HTTP adapter binds to localhost only.")

    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
            path_only = self.path.split("?", 1)[0]
            cv_match = re.fullmatch(
                r"/cv/([a-z0-9_]+)/([a-z]{2})(?:\.pdf|/[a-z0-9_]+\.pdf)",
                path_only,
            )
            letter_match = re.fullmatch(
                r"/letter/([a-z]{2})(?:\.pdf|/[a-z0-9_]+\.pdf)",
                path_only,
            )
            if cv_match is None and letter_match is None:
                self.send_error(404)
                return
            try:
                if letter_match is not None:
                    path = letter_pdf_file(ctx, letter_match.group(1))
                else:
                    path = cv_pdf_file(ctx, cv_match.group(1), cv_match.group(2))
            except (NotFoundError, DomainError):
                self.send_error(404)
                return
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header(
                "Content-Disposition",
                f'inline; filename="{path.name}"',
            )
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:  # noqa: N802 - stdlib handler name
            if self.path.split("?", 1)[0] != "/rpc":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                message = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = _error(None, "validation", "Request was not valid JSON.")
                status = 400
            else:
                with lock:
                    payload = handle_request(ctx, message)
                status = 200
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args) -> None:
            sys.stderr.write("jobtracker http: " + (fmt % args) + "\n")

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"jobtracker listening on http://{host}:{port}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Job application tracker core")
    parser.add_argument("--db", required=True, help="Path to the SQLite database")
    parser.add_argument("--sample", default=None, help="Path to the example CSV, if it is available")
    parser.add_argument(
        "--http",
        default=None,
        help="Bind the localhost HTTP adapter, for example 127.0.0.1:8765",
    )
    args = parser.parse_args(argv)
    sample = args.sample
    if sample is not None and not Path(sample).is_file():
        sample = None
    database = Database(args.db)
    ctx = Context(db=database, sample_csv=sample)
    prepare_people(ctx)
    print("jobtracker ready", file=sys.stderr)
    if args.http:
        host, port = _split_host_port(args.http)
        serve_http(ctx, host, port)
    else:
        serve_stdio(ctx)
    return 0


def _split_host_port(value: str) -> tuple[str, int]:
    if value.startswith("[") and "]" in value:
        host, _, port = value[1:].partition("]")
        port = port.lstrip(":")
    elif ":" in value:
        host, port = value.rsplit(":", 1)
    else:
        raise SystemExit("HTTP address must look like 127.0.0.1:8765.")
    try:
        parsed = int(port)
    except ValueError as exc:
        raise SystemExit("HTTP port must be a number.") from exc
    return host, parsed


def _error(request_id: object, code: str, message: str) -> dict:
    return {"id": request_id, "ok": False, "error": {"code": code, "message": message}}
