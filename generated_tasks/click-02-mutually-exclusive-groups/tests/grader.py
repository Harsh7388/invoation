"""Harbor v0.25.x verifier implementing regression-gated partial reward."""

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
        logs.append(f"$ pytest -q {nodeid} -> rc={proc.returncode}\n{proc.stdout}{proc.stderr}")
        if proc.returncode == 0:
            passed += 1
        else:
            failed += 1
    return passed, failed, "\n".join(logs)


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
    (logs_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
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
    (logs_dir / "verifier.log").write_text(feat_log + "\n--- REGRESSION ---\n" + reg_log, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
