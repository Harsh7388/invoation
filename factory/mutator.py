"""Automated mutation testing engine proving feature tests reject broken implementations."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .blueprints import get_blueprints
from .config import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REPO_DIR,
    MutantOutcome,
)
from .generator import _write_lf
from .validator import _copy_clean_worktree


def run_mutation_suite(
    repo_path: Path = DEFAULT_REPO_DIR,
    tasks_dir: Path = DEFAULT_OUTPUT_DIR,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    python_executable: str | None = None,
) -> dict:
    """Apply each task's oracle patch, inject deliberate mutants, and verify tests kill them."""
    manifest = json.loads((tasks_dir / "factory_manifest.json").read_text(encoding="utf-8"))
    base_commit = manifest["base_commit"]
    py = python_executable or sys.executable
    blueprint_map = {bp.task_id: bp for bp in get_blueprints()}

    task_reports: list[dict] = []
    total_mutants = 0
    total_killed = 0

    for entry in manifest["tasks"]:
        bp = blueprint_map[entry["task_id"]]
        task_dir = Path(entry["task_dir"])
        f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        src_test = task_dir / "tests" / Path(f2p["test_file"]).name

        outcomes: list[dict] = []
        for mutant in bp.mutants:
            total_mutants += 1
            t0 = time.perf_counter()
            with tempfile.TemporaryDirectory(prefix=f"mutant_{mutant['id']}_") as tmp:
                app_dir = Path(tmp) / "app"
                _copy_clean_worktree(repo_path, base_commit, app_dir)
                subprocess.run(
                    ["git", "apply", str(task_dir / "solution" / "solution.patch")],
                    cwd=str(app_dir),
                    capture_output=True,
                    check=True,
                )

                target_file = app_dir / mutant["file"]
                content = target_file.read_text(encoding="utf-8").replace("\r\n", "\n")
                if mutant["target"] not in content:
                    raise RuntimeError(
                        f"Mutant target not found in {mutant['file']}: {mutant['target']!r}"
                    )
                mutated = content.replace(mutant["target"], mutant["replacement"], 1)
                target_file.write_text(mutated, encoding="utf-8", newline="\n")

                dst_test = app_dir / f2p["test_file"]
                dst_test.write_text(src_test.read_text(encoding="utf-8"), encoding="utf-8")

                env = os.environ.copy()
                env["PYTHONPATH"] = str(app_dir / "src")
                proc = subprocess.run(
                    [py, "-m", "pytest", "-q", f2p["test_file"]],
                    cwd=str(app_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                killed = proc.returncode != 0
                if killed:
                    total_killed += 1

                summary_line = (proc.stdout + proc.stderr).strip().splitlines()[-1] if (proc.stdout or proc.stderr).strip() else ""
                outcome = MutantOutcome(
                    mutant_id=mutant["id"],
                    description=mutant["description"],
                    target_file=mutant["file"],
                    killed=killed,
                    exit_code=proc.returncode,
                    duration_sec=round(time.perf_counter() - t0, 2),
                    summary=summary_line,
                )
                outcomes.append(outcome.__dict__)

        task_reports.append(
            {
                "task_id": bp.task_id,
                "mutants_total": len(outcomes),
                "mutants_killed": sum(1 for o in outcomes if o["killed"]),
                "outcomes": outcomes,
            }
        )

    report = {
        "base_commit": base_commit,
        "total_mutants": total_mutants,
        "total_killed": total_killed,
        "kill_rate": round(total_killed / total_mutants, 4) if total_mutants else 0.0,
        "tasks": task_reports,
    }
    _write_lf(artifacts_dir / "mutation_report.json", json.dumps(report, indent=2) + "\n")
    return report
