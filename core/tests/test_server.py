import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from jobtracker.server import handle_request, main
from jobtracker.repository import Database
from jobtracker.services import Context

SRC = str(Path(__file__).resolve().parents[1] / "src")


def test_dispatch_rejects_unknown_methods(tmp_path):
    database = Database(tmp_path / "applications.db")
    response = handle_request(Context(database), {"id": 7, "method": "drop_table", "params": {}})
    assert response["ok"] is False
    assert response["id"] == 7
    assert response["error"]["code"] == "not_found"
    database.close()


def test_http_adapter_stays_on_localhost(tmp_path):
    with pytest.raises(SystemExit):
        main(["--db", str(tmp_path / "applications.db"), "--http", "0.0.0.0:8765"])


def test_stdio_protocol_round_trip(tmp_path):
    database = tmp_path / "applications.db"
    env = os.environ.copy()
    env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
    process = subprocess.Popen(
        [sys.executable, "-m", "jobtracker", "--db", str(database)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    payload = "\n".join(
        [
            json.dumps({"id": 1, "method": "ping", "params": {}}),
            json.dumps(
                {
                    "id": 2,
                    "method": "save_application",
                    "params": {"title": "", "company_name": "Google"},
                }
            ),
            json.dumps(
                {
                    "id": 3,
                    "method": "save_application",
                    "params": {
                        "title": "Data Engineer",
                        "company_name": "Google",
                        "applied_on": "25/08/2025",
                        "chances": "Low",
                    },
                }
            ),
        ]
    )
    stdout, stderr = process.communicate(payload + "\n", timeout=15)
    assert process.returncode == 0, stderr
    lines = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    by_id = {line["id"]: line for line in lines}
    assert by_id[1]["result"] == {"status": "ok"}
    assert by_id[2]["ok"] is False
    assert by_id[2]["error"]["code"] == "validation"
    assert by_id[3]["ok"] is True
    assert by_id[3]["result"]["status"] == "application_submitted"
