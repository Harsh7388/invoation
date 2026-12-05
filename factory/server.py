"""Zero-dependency HTTP server for the Task Factory Inspector UI and JSON API."""

from __future__ import annotations

import json
import mimetypes
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .config import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_BASE_COMMIT,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REPO_DIR,
    WORKSPACE_ROOT,
    resolve_python_executable,
)
from .generator import generate_all_tasks
from .mutator import run_mutation_suite
from .validator import validate_all_tasks

WEB_ROOT = WORKSPACE_ROOT / "web"

TASK_INSPECTABLE_FILES = {
    "instruction": "instruction.md",
    "task_toml": "task.toml",
    "dockerfile": "environment/Dockerfile",
    "patch": "solution/solution.patch",
    "solve": "solution/solve.sh",
    "test_sh": "tests/test.sh",
    "fail_to_pass": "tests/fail_to_pass.json",
    "pass_to_pass": "tests/pass_to_pass.json",
    "grader": "tests/grader.py",
}


def _read_json_or_none(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_task_bundle(task_dir: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for key, rel in TASK_INSPECTABLE_FILES.items():
        fp = task_dir / rel
        if fp.exists():
            files[rel] = fp.read_text(encoding="utf-8")

    f2p_path = task_dir / "tests" / "fail_to_pass.json"
    if f2p_path.exists():
        f2p = json.loads(f2p_path.read_text(encoding="utf-8"))
        feat_name = Path(f2p["test_file"]).name
        feat_fp = task_dir / "tests" / feat_name
        if feat_fp.exists():
            files[f"tests/{feat_name}"] = feat_fp.read_text(encoding="utf-8")
    return files


def build_state_payload() -> dict:
    """Assemble live workspace state from generated_tasks/ and validation_artifacts/."""
    manifest = _read_json_or_none(DEFAULT_OUTPUT_DIR / "factory_manifest.json")
    validation = _read_json_or_none(DEFAULT_ARTIFACTS_DIR / "validation_report.json")
    mutation = _read_json_or_none(DEFAULT_ARTIFACTS_DIR / "mutation_report.json")

    task_files: dict[str, dict[str, str]] = {}
    if manifest:
        for entry in manifest.get("tasks", []):
            task_dir = Path(entry["task_dir"])
            if task_dir.exists():
                task_files[entry["task_id"]] = _collect_task_bundle(task_dir)

    return {
        "manifest": manifest,
        "validation": validation,
        "mutation": mutation,
        "task_files": task_files,
    }


def export_static_data(output_path: Path | None = None) -> Path:
    """Write static JSON snapshot into web/data.json for zero-backend hosting (e.g. Vercel)."""
    target = output_path or (WEB_ROOT / "data.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = build_state_payload()
    with target.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, indent=2) + "\n")
    return target


class WorkbenchHandler(BaseHTTPRequestHandler):
    """Serves static frontend assets and Task Factory control endpoints."""

    def log_message(self, format: str, *args: object) -> None:
        return

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            self._send_json(build_state_payload())
            return

        rel = "index.html" if parsed.path in ("/", "") else parsed.path.lstrip("/")
        candidate = (WEB_ROOT / rel).resolve()
        if not str(candidate).startswith(str(WEB_ROOT.resolve())) or not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return

        mime, _ = mimetypes.guess_type(str(candidate))
        data = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/run-pipeline":
            if not (DEFAULT_REPO_DIR / ".git").exists():
                self._send_json(
                    {
                        "ok": False,
                        "error": "repos/click is not present in this hosted container; showing verified artifacts.",
                    },
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            py_exec = resolve_python_executable()
            manifest = generate_all_tasks(
                repo_path=DEFAULT_REPO_DIR,
                output_dir=DEFAULT_OUTPUT_DIR,
                expected_commit=DEFAULT_BASE_COMMIT,
                python_executable=py_exec,
            )
            val = validate_all_tasks(
                repo_path=DEFAULT_REPO_DIR,
                tasks_dir=DEFAULT_OUTPUT_DIR,
                artifacts_dir=DEFAULT_ARTIFACTS_DIR,
                python_executable=py_exec,
            )
            mut = run_mutation_suite(
                repo_path=DEFAULT_REPO_DIR,
                tasks_dir=DEFAULT_OUTPUT_DIR,
                artifacts_dir=DEFAULT_ARTIFACTS_DIR,
                python_executable=py_exec,
            )
            self._send_json({"ok": True, "manifest": manifest, "validation": val, "mutation": mut})
            return

        self._send_json({"error": "Unknown endpoint"}, status=HTTPStatus.NOT_FOUND)


def serve_workbench(host: str = "127.0.0.1", port: int = 8420) -> None:
    """Start blocking HTTP server for the Task Factory UI."""
    server = ThreadingHTTPServer((host, port), WorkbenchHandler)
    print(f"Task Factory Workbench running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
