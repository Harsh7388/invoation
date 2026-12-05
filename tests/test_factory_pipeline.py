"""Verification tests for the Coding Task Factory package."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from factory.config import DEFAULT_BASE_COMMIT, DEFAULT_OUTPUT_DIR


def _load_grader():
    grader_path = DEFAULT_OUTPUT_DIR / "click-01-duration-param-type" / "tests" / "grader.py"
    spec = importlib.util.spec_from_file_location("harbor_grader", grader_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_reward_formula_matches_harbor_spec():
    grader = _load_grader()
    assert grader.compute_reward(feature_passed=4, feature_total=4, regression_failed=0) == 1.0
    assert grader.compute_reward(feature_passed=2, feature_total=4, regression_failed=0) == 0.5
    assert grader.compute_reward(feature_passed=4, feature_total=4, regression_failed=1) == 0.0
    assert grader.compute_reward(feature_passed=0, feature_total=4, regression_failed=0) == 0.0


def test_generated_tasks_structure_and_isolation():
    manifest = json.loads((DEFAULT_OUTPUT_DIR / "factory_manifest.json").read_text(encoding="utf-8"))
    assert manifest["repo"] == "pallets/click"
    assert manifest["base_commit"] == DEFAULT_BASE_COMMIT
    assert manifest["clean_checkout"] is True
    assert len(manifest["tasks"]) == 5

    for entry in manifest["tasks"]:
        task_dir = Path(entry["task_dir"])
        for req in (
            "instruction.md",
            "task.toml",
            "environment/Dockerfile",
            "solution/solve.sh",
            "solution/solution.patch",
            "tests/test.sh",
            "tests/grader.py",
            "tests/fail_to_pass.json",
            "tests/pass_to_pass.json",
        ):
            fp = task_dir / req
            assert fp.exists(), f"Missing {fp}"

        # Shell scripts & patches must use LF endings for Linux Docker containers
        for lf_file in ("solution/solve.sh", "tests/test.sh", "solution/solution.patch"):
            raw = (task_dir / lf_file).read_bytes()
            assert b"\r\n" not in raw, f"CRLF detected in {task_dir / lf_file}"

        # Dockerfile must not leak solution/ or tests/
        dockerfile = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
        assert DEFAULT_BASE_COMMIT in dockerfile
        assert "solution" not in dockerfile
        assert "/tests" not in dockerfile

        # instruction.md must not leak patch diffs
        instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
        assert "diff --git" not in instr
        assert "solution.patch" not in instr
