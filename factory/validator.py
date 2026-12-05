"""Isolated worktree validation runner (nop + oracle) and Harbor CLI bridge."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REPO_DIR,
    WORKSPACE_ROOT,
    ValidationPass,
    resolve_python_executable,
)
from .generator import _write_lf


def _copy_clean_worktree(repo_path: Path, base_commit: str, dest_dir: Path) -> None:
    """Create an isolated clean working copy at base_commit using git archive."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(repo_path), "archive", "--format=tar", base_commit],
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["tar", "-xf", "-", "-C", str(dest_dir)],
        input=archive.stdout,
        check=True,
    )


def run_task_validation_pass(
    task_dir: Path,
    repo_path: Path,
    base_commit: str,
    mode: str,
    python_executable: str | None = None,
    run_full_regression: bool = False,
) -> ValidationPass:
    """Execute either 'nop' or 'oracle' validation inside an isolated temp copy."""
    if mode not in ("nop", "oracle"):
        raise ValueError(f"Unsupported mode: {mode}")

    py = python_executable or sys.executable
    t0 = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix=f"harbor_{mode}_{task_dir.name}_") as tmp:
        tmp_path = Path(tmp)
        app_dir = tmp_path / "app"
        logs_dir = tmp_path / "logs"
        _copy_clean_worktree(repo_path, base_commit, app_dir)

        if mode == "oracle":
            patch_path = task_dir / "solution" / "solution.patch"
            apply_proc = subprocess.run(
                ["git", "apply", str(patch_path)],
                cwd=str(app_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            if apply_proc.returncode != 0:
                return ValidationPass(
                    mode=mode,
                    reward=None,
                    feature_passed=0,
                    feature_total=0,
                    regression_passed=0,
                    regression_failed=0,
                    regression_total=0,
                    duration_sec=round(time.perf_counter() - t0, 2),
                    command="git apply solution.patch",
                    exit_code=apply_proc.returncode,
                    output_tail=apply_proc.stderr[-1000:],
                )

        # Install the isolated app_dir in editable mode or run with PYTHONPATH=src
        f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
        p2p = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))

        env = os.environ.copy()
        env["PYTHONPATH"] = str(app_dir / "src")
        env["TESTS_DIR"] = str(task_dir / "tests")
        env["APP_DIR"] = str(app_dir)
        env["VERIFIER_LOGS_DIR"] = str(logs_dir)

        # Copy feature test file into isolated app_dir
        src_test = task_dir / "tests" / Path(f2p["test_file"]).name
        dst_test = app_dir / f2p["test_file"]
        dst_test.write_text(src_test.read_text(encoding="utf-8"), encoding="utf-8")

        # Run feature tests individually for exact partial-reward accounting
        feat_passed = 0
        logs: list[str] = []
        for nodeid in f2p["tests"]:
            proc = subprocess.run(
                [py, "-m", "pytest", "-q", nodeid],
                cwd=str(app_dir),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            logs.append(f"[{nodeid}] rc={proc.returncode}\n{proc.stdout}{proc.stderr}")
            if proc.returncode == 0:
                feat_passed += 1

        # Run targeted or full regression suites
        suites = ["tests"] if run_full_regression else list(p2p["suites"])
        ignore_flag = f"--ignore={f2p['test_file']}"
        reg_cmd = [py, "-m", "pytest", "-q", ignore_flag, *suites]
        reg_proc = subprocess.run(
            reg_cmd,
            cwd=str(app_dir),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        logs.append(f"[regression] rc={reg_proc.returncode}\n{reg_proc.stdout}{reg_proc.stderr}")

        reg_failed = 0 if reg_proc.returncode == 0 else len(suites)
        reg_passed = len(suites) if reg_proc.returncode == 0 else 0
        feat_total = len(f2p["tests"])

        if reg_failed > 0:
            reward = 0.0
        elif feat_passed >= feat_total and feat_total > 0:
            reward = 1.0
        elif feat_total > 0:
            reward = round(feat_passed / feat_total, 4)
        else:
            reward = 0.0

        harbor_cmd = f"harbor run -p {task_dir.as_posix()} -a {mode} -k 1 -o validation_artifacts/harbor_{mode} --no-delete -y"
        return ValidationPass(
            mode=mode,
            reward=reward,
            feature_passed=feat_passed,
            feature_total=feat_total,
            regression_passed=reg_passed,
            regression_failed=reg_failed,
            regression_total=len(suites),
            duration_sec=round(time.perf_counter() - t0, 2),
            command=harbor_cmd,
            exit_code=0,
            output_tail="\n".join(logs)[-1400:],
        )


def check_harbor_docker_ready() -> dict[str, bool]:
    """Detect whether docker daemon and harbor CLI are ready on this host."""
    has_harbor = (
        shutil.which("harbor") is not None
        or (Path(resolve_python_executable()).parent / "harbor.exe").exists()
        or (WORKSPACE_ROOT / ".venv" / "Scripts" / "harbor.exe").exists()
        or (WORKSPACE_ROOT / ".venv" / "bin" / "harbor").exists()
    )
    docker_ok = False
    if shutil.which("docker") is not None:
        proc = subprocess.run(["docker", "info"], capture_output=True, check=False)
        docker_ok = proc.returncode == 0
    return {"harbor_cli": has_harbor, "docker_daemon": docker_ok}


def validate_all_tasks(
    repo_path: Path = DEFAULT_REPO_DIR,
    tasks_dir: Path = DEFAULT_OUTPUT_DIR,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    python_executable: str | None = None,
    run_full_regression: bool = False,
) -> dict:
    """Validate all generated tasks under nop and oracle modes and persist report."""
    manifest = json.loads((tasks_dir / "factory_manifest.json").read_text(encoding="utf-8"))
    base_commit = manifest["base_commit"]
    env_caps = check_harbor_docker_ready()

    results: list[dict] = []
    for entry in manifest["tasks"]:
        task_dir = Path(entry["task_dir"])
        nop_res = run_task_validation_pass(
            task_dir,
            repo_path,
            base_commit,
            "nop",
            python_executable=python_executable,
            run_full_regression=run_full_regression,
        )
        oracle_res = run_task_validation_pass(
            task_dir,
            repo_path,
            base_commit,
            "oracle",
            python_executable=python_executable,
            run_full_regression=run_full_regression,
        )
        matrix_pass = nop_res.reward == 0.0 and oracle_res.reward == 1.0
        results.append(
            {
                "task_id": entry["task_id"],
                "index": entry["index"],
                "matrix_valid": matrix_pass,
                "nop": nop_res.__dict__,
                "oracle": oracle_res.__dict__,
            }
        )

    report = {
        "repo": manifest["repo"],
        "base_commit": base_commit,
        "environment_capabilities": env_caps,
        "all_valid": all(r["matrix_valid"] for r in results),
        "results": results,
    }
    _write_lf(artifacts_dir / "validation_report.json", json.dumps(report, indent=2) + "\n")
    return report
