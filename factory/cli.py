"""Command-line interface for the Innodata Track 1 Coding Task Factory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_BASE_COMMIT,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_REPO_DIR,
    resolve_python_executable,
)
from .generator import generate_all_tasks
from .mutator import run_mutation_suite
from .server import export_static_data, serve_workbench
from .validator import validate_all_tasks


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m factory",
        description="Automated Harbor v0.25.x Task Factory for pallets/click",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate", help="Analyze repo and emit 5 Harbor task packages")
    p_gen.add_argument("--repo", type=Path, default=DEFAULT_REPO_DIR)
    p_gen.add_argument("--out", type=Path, default=DEFAULT_OUTPUT_DIR)
    p_gen.add_argument("--commit", default=DEFAULT_BASE_COMMIT)

    p_val = sub.add_parser("validate", help="Run nop & oracle verification on generated tasks")
    p_val.add_argument("--repo", type=Path, default=DEFAULT_REPO_DIR)
    p_val.add_argument("--tasks", type=Path, default=DEFAULT_OUTPUT_DIR)
    p_val.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS_DIR)
    p_val.add_argument("--full-regression", action="store_true")

    p_mut = sub.add_parser("mutate", help="Run deliberate mutation testing against feature suites")
    p_mut.add_argument("--repo", type=Path, default=DEFAULT_REPO_DIR)
    p_mut.add_argument("--tasks", type=Path, default=DEFAULT_OUTPUT_DIR)
    p_mut.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS_DIR)

    p_all = sub.add_parser("pipeline", help="Run generate + validate + mutate end-to-end")
    p_all.add_argument("--repo", type=Path, default=DEFAULT_REPO_DIR)
    p_all.add_argument("--out", type=Path, default=DEFAULT_OUTPUT_DIR)
    p_all.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS_DIR)
    p_all.add_argument("--commit", default=DEFAULT_BASE_COMMIT)
    p_all.add_argument("--full-regression", action="store_true")

    p_srv = sub.add_parser("serve", help="Start the local Task Factory Inspector web UI")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8420)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    py_exec = resolve_python_executable()

    if args.command == "generate":
        manifest = generate_all_tasks(
            repo_path=args.repo,
            output_dir=args.out,
            expected_commit=args.commit,
            python_executable=py_exec,
        )
        export_static_data()
        print(json.dumps(manifest, indent=2))
        return 0

    if args.command == "validate":
        report = validate_all_tasks(
            repo_path=args.repo,
            tasks_dir=args.tasks,
            artifacts_dir=args.artifacts,
            python_executable=py_exec,
            run_full_regression=args.full_regression,
        )
        export_static_data()
        print(json.dumps(report, indent=2))
        return 0 if report["all_valid"] else 1

    if args.command == "mutate":
        report = run_mutation_suite(
            repo_path=args.repo,
            tasks_dir=args.tasks,
            artifacts_dir=args.artifacts,
            python_executable=py_exec,
        )
        export_static_data()
        print(json.dumps(report, indent=2))
        return 0 if report["kill_rate"] == 1.0 else 1

    if args.command == "pipeline":
        manifest = generate_all_tasks(
            repo_path=args.repo,
            output_dir=args.out,
            expected_commit=args.commit,
            python_executable=py_exec,
        )
        val_report = validate_all_tasks(
            repo_path=args.repo,
            tasks_dir=args.out,
            artifacts_dir=args.artifacts,
            python_executable=py_exec,
            run_full_regression=args.full_regression,
        )
        mut_report = run_mutation_suite(
            repo_path=args.repo,
            tasks_dir=args.out,
            artifacts_dir=args.artifacts,
            python_executable=py_exec,
        )
        export_static_data()
        combined = {
            "generated": len(manifest["tasks"]),
            "base_commit": manifest["base_commit"],
            "all_matrix_valid": val_report["all_valid"],
            "mutation_kill_rate": mut_report["kill_rate"],
        }
        print(json.dumps(combined, indent=2))
        return 0 if (val_report["all_valid"] and mut_report["kill_rate"] == 1.0) else 1

    if args.command == "serve":
        serve_workbench(host=args.host, port=args.port)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
