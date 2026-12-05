#!/usr/bin/env bash
set -euo pipefail

export TESTS_DIR="/tests"
export APP_DIR="/app"
export VERIFIER_LOGS_DIR="/logs/verifier"

python /tests/grader.py
