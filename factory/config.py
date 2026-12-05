"""Configuration and domain models for the pallets/click Harbor Task Factory."""

from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
import sys

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO_DIR = WORKSPACE_ROOT / "repos" / "click"
DEFAULT_OUTPUT_DIR = WORKSPACE_ROOT / "generated_tasks"
DEFAULT_ARTIFACTS_DIR = WORKSPACE_ROOT / "validation_artifacts"


def resolve_python_executable() -> str:
    """Prefer workspace .venv Python when pytest is missing from sys.executable."""
    if importlib.util.find_spec("pytest") is not None:
        return sys.executable
    for candidate in (
        WORKSPACE_ROOT / ".venv" / "Scripts" / "python.exe",
        WORKSPACE_ROOT / ".venv" / "bin" / "python",
    ):
        if candidate.exists():
            return str(candidate)
    return sys.executable

REPO_SLUG = "pallets/click"
REPO_URL = "https://github.com/pallets/click.git"
DEFAULT_TAG = "8.5.1"
DEFAULT_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
REPO_LICENSE = "BSD-3-Clause"
HARBOR_SPEC_VERSION = "0.25.x"


@dataclass(frozen=True)
class TaskBlueprint:
    """Specification for a single substantively distinct feature task."""

    task_id: str
    index: str
    title: str
    variation_axis: str
    subsystem: str
    target_files: tuple[str, ...]
    difficulty: str
    summary: str
    instruction_md: str
    file_edits: dict[str, tuple[str, str]]
    test_filename: str
    test_code: str
    fail_to_pass: tuple[str, ...]
    pass_to_pass_suites: tuple[str, ...]
    mutants: tuple[dict[str, str], ...] = field(default_factory=tuple)


@dataclass
class RepoSnapshot:
    """Verified clean-commit snapshot of the target repository."""

    repo_path: Path
    repo_slug: str
    base_commit: str
    tag: str
    is_clean: bool
    python_files: list[str]
    test_files: list[str]
    symbol_index: dict[str, list[str]]
    regression_nodeids: list[str]


@dataclass
class ValidationPass:
    """Result of executing a single validation mode (nop or oracle)."""

    mode: str  # "nop" or "oracle"
    reward: float | None
    feature_passed: int
    feature_total: int
    regression_passed: int
    regression_failed: int
    regression_total: int
    duration_sec: float
    command: str
    exit_code: int
    output_tail: str


@dataclass
class MutantOutcome:
    """Result of executing a single deliberate mutation against feature tests."""

    mutant_id: str
    description: str
    target_file: str
    killed: bool
    exit_code: int
    duration_sec: float
    summary: str
