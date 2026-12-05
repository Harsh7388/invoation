"""Repository inspection, git commit verification, AST symbol indexing, and pytest discovery."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

from .config import DEFAULT_TAG, REPO_SLUG, RepoSnapshot


def _run_git(repo_path: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def verify_clean_checkout(repo_path: Path, expected_commit: str | None = None) -> tuple[str, str, bool]:
    """Verify git repository exists, is clean, and matches optional expected commit."""
    if not (repo_path / ".git").exists():
        raise FileNotFoundError(f"Not a git repository: {repo_path}")

    head_sha = _run_git(repo_path, "rev-parse", "HEAD")
    if expected_commit and head_sha != expected_commit:
        raise RuntimeError(
            f"HEAD {head_sha} does not match expected base_commit {expected_commit}"
        )

    status = _run_git(repo_path, "status", "--porcelain")
    is_clean = status == ""
    try:
        tag = _run_git(repo_path, "describe", "--tags", "--exact-match", head_sha)
    except subprocess.CalledProcessError:
        tag = DEFAULT_TAG
    return head_sha, tag, is_clean


def index_python_symbols(repo_path: Path) -> tuple[list[str], dict[str, list[str]]]:
    """Extract top-level classes and functions per source file using Python AST."""
    src_root = repo_path / "src"
    python_files: list[str] = []
    symbol_index: dict[str, list[str]] = {}

    for py_file in sorted(src_root.rglob("*.py")):
        rel = py_file.relative_to(repo_path).as_posix()
        python_files.append(rel)
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
        except SyntaxError:
            symbol_index[rel] = []
            continue

        symbols: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    f"{node.name}.{m.name}"
                    for m in node.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and not m.name.startswith("__")
                ]
                symbols.append(node.name)
                symbols.extend(methods[:8])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append(node.name)
        symbol_index[rel] = symbols

    return python_files, symbol_index


def discover_regression_tests(
    repo_path: Path, python_executable: str | None = None, limit_collect: bool = False
) -> tuple[list[str], list[str]]:
    """List test files and collect pytest nodeids from the baseline repo."""
    tests_root = repo_path / "tests"
    test_files = [
        p.relative_to(repo_path).as_posix()
        for p in sorted(tests_root.rglob("test_*.py"))
    ]

    py = python_executable or sys.executable
    cmd = [py, "-m", "pytest", "--collect-only", "-q", "-m", "not stress"]
    proc = subprocess.run(
        cmd,
        cwd=str(repo_path),
        capture_output=True,
        text=True,
        check=False,
    )
    nodeids: list[str] = []
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            stripped = line.strip()
            if "::" in stripped and not stripped.startswith("<"):
                nodeids.append(stripped)
                if limit_collect and len(nodeids) >= 250:
                    break
    return test_files, nodeids


def analyze_repository(
    repo_path: Path,
    expected_commit: str | None = None,
    python_executable: str | None = None,
) -> RepoSnapshot:
    """Run full static + pytest discovery pass on a clean pallets/click checkout."""
    head_sha, tag, is_clean = verify_clean_checkout(repo_path, expected_commit)
    python_files, symbol_index = index_python_symbols(repo_path)
    test_files, nodeids = discover_regression_tests(repo_path, python_executable)
    return RepoSnapshot(
        repo_path=repo_path,
        repo_slug=REPO_SLUG,
        base_commit=head_sha,
        tag=tag,
        is_clean=is_clean,
        python_files=python_files,
        test_files=test_files,
        symbol_index=symbol_index,
        regression_nodeids=nodeids,
    )
