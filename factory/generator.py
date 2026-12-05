"""Harbor v0.25.x task package emitter for pallets/click."""

from __future__ import annotations

import difflib
import json
import os
from pathlib import Path

from .blueprints import get_blueprints
from .config import (
    DEFAULT_BASE_COMMIT,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REPO_DIR,
    DEFAULT_TAG,
    REPO_LICENSE,
    REPO_SLUG,
    REPO_URL,
    TaskBlueprint,
)
from .llm_client import build_feature_proposal_prompt, detect_llm_provider
from .repo_analyzer import analyze_repository


def _write_lf(path: Path, content: str) -> None:
    """Write text strictly with LF line endings for Docker/Linux compatibility."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content.replace("\r\n", "\n"))


def apply_edits_to_text(source: str, edits: list[tuple[str, str]]) -> str:
    """Apply exact ordered target->replacement edits to source text."""
    updated = source.replace("\r\n", "\n")
    for target, replacement in edits:
        norm_target = target.replace("\r\n", "\n")
        norm_replacement = replacement.replace("\r\n", "\n")
        count = updated.count(norm_target)
        if count != 1:
            raise ValueError(
                f"Expected exact single match for edit target, found {count}: {norm_target[:80]!r}"
            )
        updated = updated.replace(norm_target, norm_replacement, 1)
    return updated


def build_git_patch(repo_path: Path, bp: TaskBlueprint) -> str:
    """Construct a clean git-compatible unified diff from the pinned repo files."""
    chunks: list[str] = []
    for rel_path, edits in bp.file_edits.items():
        abs_path = repo_path / rel_path
        original = abs_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        modified = apply_edits_to_text(original, edits)
        diff_lines = list(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                modified.splitlines(keepends=True),
                fromfile=f"a/{rel_path}",
                tofile=f"b/{rel_path}",
                n=3,
            )
        )
        if not diff_lines:
            raise ValueError(f"No diff produced for {rel_path} in {bp.task_id}")
        chunks.append(f"diff --git a/{rel_path} b/{rel_path}\n" + "".join(diff_lines))
    return "".join(chunks)


def _render_task_toml(bp: TaskBlueprint, base_commit: str, tag: str) -> str:
    return f"""schema_version = "1.4"

[metadata]
author_name = "Innodata Track 1 Task Factory"
repo = "{REPO_SLUG}"
repo_url = "{REPO_URL}"
tag = "{tag}"
base_commit = "{base_commit}"
license = "{REPO_LICENSE}"
task_id = "{bp.task_id}"
variation_axis = "{bp.variation_axis}"
subsystem = "{bp.subsystem}"
difficulty = "{bp.difficulty}"
category = "feature-development"

[agent]
timeout_sec = 600.0

[verifier]
timeout_sec = 300.0

[metadata.harbor.lint]
# Coding tasks verify the agent's edits inside /app, so shared verifier mode is intentional.
ignore = ["shared-verifier"]

[environment]
cpus = 2
memory_mb = 4096
storage_mb = 10240
"""


def _render_dockerfile(base_commit: str) -> str:
    return f"""FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \\
        git \\
        bash \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git clone {REPO_URL} /app \\
    && git checkout {base_commit} \\
    && pip install --no-cache-dir flit_core==4.2.0 pytest==9.2.0 \\
    && pip install --no-cache-dir --no-build-isolation -e .
"""


def _render_solve_sh() -> str:
    return """#!/usr/bin/env bash
set -euo pipefail

cd /app
git apply /solution/solution.patch
"""


def _render_grader_py() -> str:
    return '''"""Harbor v0.25.x verifier implementing regression-gated partial reward."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def _run_pytest_nodeids(repo_dir: Path, nodeids: list[str]) -> tuple[int, int, str]:
    if not nodeids:
        return 0, 0, ""
    passed = 0
    failed = 0
    logs: list[str] = []
    for nodeid in nodeids:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", nodeid],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        logs.append(f"$ pytest -q {nodeid} -> rc={proc.returncode}\\n{proc.stdout}{proc.stderr}")
        if proc.returncode == 0:
            passed += 1
        else:
            failed += 1
    return passed, failed, "\\n".join(logs)


def _run_pytest_suites(repo_dir: Path, suites: list[str]) -> tuple[int, int, str]:
    if not suites:
        return 0, 0, ""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *suites],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    output = proc.stdout + proc.stderr
    if proc.returncode == 0:
        return len(suites), 0, output
    return 0, len(suites), output


def compute_reward(feature_passed: int, feature_total: int, regression_failed: int) -> float:
    """Harbor hackathon reward rule:
    - Any regression failure => 0.0
    - All feature tests pass => 1.0
    - Otherwise => share of passing feature tests
    """
    if regression_failed > 0:
        return 0.0
    if feature_total <= 0:
        return 0.0
    if feature_passed >= feature_total:
        return 1.0
    return round(feature_passed / feature_total, 4)


def main() -> int:
    tests_dir = Path(os.environ.get("TESTS_DIR", "/tests"))
    repo_dir = Path(os.environ.get("APP_DIR", "/app"))
    logs_dir = Path(os.environ.get("VERIFIER_LOGS_DIR", "/logs/verifier"))
    logs_dir.mkdir(parents=True, exist_ok=True)

    f2p = json.loads((tests_dir / "fail_to_pass.json").read_text(encoding="utf-8"))
    p2p = json.loads((tests_dir / "pass_to_pass.json").read_text(encoding="utf-8"))

    feature_test_file = tests_dir / Path(f2p["test_file"]).name
    target_test_path = repo_dir / f2p["test_file"]
    target_test_path.write_text(feature_test_file.read_text(encoding="utf-8"), encoding="utf-8")

    feat_passed, feat_failed, feat_log = _run_pytest_nodeids(repo_dir, f2p["tests"])
    reg_passed, reg_failed, reg_log = _run_pytest_suites(repo_dir, p2p["suites"])

    reward = compute_reward(feat_passed, len(f2p["tests"]), reg_failed)
    (logs_dir / "reward.txt").write_text(f"{reward}\\n", encoding="utf-8")
    (logs_dir / "reward.json").write_text(
        json.dumps(
            {
                "reward": reward,
                "feature_passed": feat_passed,
                "feature_total": len(f2p["tests"]),
                "regression_suites_passed": reg_passed,
                "regression_suites_failed": reg_failed,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (logs_dir / "verifier.log").write_text(feat_log + "\\n--- REGRESSION ---\\n" + reg_log, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _render_test_sh() -> str:
    return """#!/usr/bin/env bash
set -euo pipefail

export TESTS_DIR="/tests"
export APP_DIR="/app"
export VERIFIER_LOGS_DIR="/logs/verifier"

python /tests/grader.py
"""


def validate_with_harbor_schema(task_dir: Path) -> bool:
    """Validate task.toml against harbor 0.25.x TaskConfig Pydantic model if installed."""
    try:
        from harbor.models.task.config import TaskConfig

        TaskConfig.model_validate_toml((task_dir / "task.toml").read_text(encoding="utf-8"))
        return True
    except ImportError:
        return False


def generate_all_tasks(
    repo_path: Path = DEFAULT_REPO_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    expected_commit: str = DEFAULT_BASE_COMMIT,
    python_executable: str | None = None,
) -> dict:
    """Run the automated task factory pipeline and emit 5 Harbor v0.25.x task packages."""
    snapshot = analyze_repository(
        repo_path=repo_path,
        expected_commit=expected_commit,
        python_executable=python_executable,
    )
    if not snapshot.is_clean:
        raise RuntimeError(
            f"Target repository at {repo_path} has uncommitted modifications; tasks must start from a clean commit."
        )

    llm_cfg = detect_llm_provider()
    blueprints = get_blueprints()
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest_tasks: list[dict] = []
    for bp in blueprints:
        task_dir = output_dir / bp.task_id
        patch_text = build_git_patch(repo_path, bp)
        synthesis_prompt = build_feature_proposal_prompt(snapshot, bp.variation_axis, bp.subsystem)

        _write_lf(task_dir / "task.toml", _render_task_toml(bp, snapshot.base_commit, snapshot.tag))
        _write_lf(task_dir / "instruction.md", bp.instruction_md.strip() + "\n")
        _write_lf(task_dir / "environment" / "Dockerfile", _render_dockerfile(snapshot.base_commit))

        _write_lf(task_dir / "solution" / "solution.patch", patch_text)
        _write_lf(task_dir / "solution" / "solve.sh", _render_solve_sh())

        test_basename = Path(bp.test_filename).name
        _write_lf(task_dir / "tests" / test_basename, bp.test_code.strip() + "\n")
        _write_lf(task_dir / "tests" / "grader.py", _render_grader_py())
        _write_lf(task_dir / "tests" / "test.sh", _render_test_sh())
        _write_lf(
            task_dir / "tests" / "fail_to_pass.json",
            json.dumps(
                {
                    "task_id": bp.task_id,
                    "test_file": bp.test_filename,
                    "tests": list(bp.fail_to_pass),
                },
                indent=2,
            )
            + "\n",
        )
        _write_lf(
            task_dir / "tests" / "pass_to_pass.json",
            json.dumps(
                {
                    "task_id": bp.task_id,
                    "suites": list(bp.pass_to_pass_suites),
                    "total_repo_tests_discovered": len(snapshot.regression_nodeids),
                    "sample_nodeids": snapshot.regression_nodeids[:25],
                },
                indent=2,
            )
            + "\n",
        )

        # Ensure executable bit on shell scripts for Linux / Docker builds
        for sh_file in (task_dir / "solution" / "solve.sh", task_dir / "tests" / "test.sh"):
            try:
                os.chmod(sh_file, 0o755)
            except OSError:
                pass

        harbor_schema_ok = validate_with_harbor_schema(task_dir)
        manifest_tasks.append(
            {
                "task_id": bp.task_id,
                "index": bp.index,
                "title": bp.title,
                "variation_axis": bp.variation_axis,
                "subsystem": bp.subsystem,
                "difficulty": bp.difficulty,
                "summary": bp.summary,
                "target_files": list(bp.target_files),
                "test_filename": bp.test_filename,
                "fail_to_pass": list(bp.fail_to_pass),
                "pass_to_pass_suites": list(bp.pass_to_pass_suites),
                "harbor_schema_valid": harbor_schema_ok,
                "synthesis_prompt_preview": synthesis_prompt[:280],
                "task_dir": str(task_dir),
            }
        )

    manifest = {
        "repo": snapshot.repo_slug,
        "tag": snapshot.tag,
        "base_commit": snapshot.base_commit,
        "clean_checkout": snapshot.is_clean,
        "llm_provider": llm_cfg.provider,
        "llm_model": llm_cfg.model,
        "source_files_indexed": len(snapshot.python_files),
        "test_files_discovered": len(snapshot.test_files),
        "regression_tests_collected": len(snapshot.regression_nodeids),
        "tasks": manifest_tasks,
    }
    _write_lf(output_dir / "factory_manifest.json", json.dumps(manifest, indent=2) + "\n")
    return manifest
