# Technical Report: Automated Harbor v0.25.x Coding Task Factory (`pallets/click`)

## 1. Repository Selection Rationale
Among the three permitted Track 1 repositories (`pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`), **`pallets/click`** was selected at stable release tag **`8.5.1`** (`base_commit = cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause):

| Criterion | `pallets/click` (Selected) | `colinhacks/zod` | `open-source-parsers/jsoncpp` |
|---|---|---|---|
| Runtime & Test Runner | Python 3.10+ / `pytest` | Node.js / `pnpm build` + `vitest` | C++ / `CMake` + `ctest` |
| Baseline Build Overhead | Editable pure-Python (`flit_core`) | TypeScript build step per change | Full C++ compile/link cycle |
| Baseline Suite Speed | `2350 passed` (`-m 'not stress'`) in ~12s | Medium | Slower container rebuilds |
| Subsystem Surface | Distinct modules (`types`, `core`, `formatting`, `termui`, `testing`) | Schema/type inference heavy | Narrower JSON parser/writer API |

At `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, `click` enforces `filterwarnings = ["error"]` in `pyproject.toml`, guaranteeing zero silent warning regressions.

## 2. Pipeline Architecture
The automated pipeline (`factory/`) runs in four deterministic stages:

1. **Clean-Commit AST & Test Probe (`factory/repo_analyzer.py`)**
   - Verifies `git rev-parse HEAD` matches the pinned 40-char `base_commit` and `git status --porcelain` is empty.
   - Parses `src/click/*.py` via Python's `ast` module to index 17 source modules and public classes/methods.
   - Executes `pytest --collect-only -q -m "not stress"`, indexing 2,459 baseline tests across 43 test files.
2. **5-Axis Feature Synthesis (`factory/blueprints.py`, `factory/llm_client.py`)**
   - Supports optional live LLM synthesis via environment variables (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) grounded with AST symbol maps, paired with deterministic AST-anchored blueprints when offline so judges can reproduce exact runs without external API dependencies.
3. **Harbor `v0.25.x` Package Emitter (`factory/generator.py`)**
   - Generates clean `git apply`-compatible unified diffs (`solution/solution.patch`), LF-normalized shell scripts (`solution/solve.sh`, `tests/test.sh`), isolated `environment/Dockerfile` pinned to `base_commit`, `instruction.md` (zero patch/test leakage), `tests/fail_to_pass.json`, `tests/pass_to_pass.json`, `tests/grader.py`, and `task.toml` validated against `harbor.models.task.config.TaskConfig`.
4. **Validation Matrix & Mutation Engine (`factory/validator.py`, `factory/mutator.py`)**
   - Creates isolated clean worktrees via `git archive` at `base_commit`.
   - Runs **Baseline (`nop`)** and **Oracle (`oracle`)** passes implementing Harbor's exact reward rules (`0.0` if any regression test fails; `1.0` if all feature & regression tests pass; otherwise `passed_feature / total_feature`).
   - Runs **Mutation Testing** by applying each reference patch, injecting 3 deliberate behavioral bugs per task (15 mutants total), and verifying the feature test suite catches every mutant.

## 3. Substantive Task Variation Strategy
Each of the 5 generated tasks alters a distinct subsystem, rule engine, and interaction pattern:

| Index | Task ID | Subsystem | Behavioral Variation Axis |
|---|---|---|---|
| `01` | `click-01-duration-param-type` | `click.types` | Custom `Duration` / `DURATION` parser converting compound strings (`1h30m`, `500ms`) into `timedelta` with open/closed bounds and negative-value guards |
| `02` | `click-02-mutually-exclusive-groups` | `click.core` | Cross-parameter `conflict_group` constraint enforcement driven by `ParameterSource` (`COMMANDLINE`/`ENVIRONMENT` vs `DEFAULT`), `resilient_parsing` bypass, and definition-time validation |
| `03` | `click-03-json-schema-help` | `click.core` | Structured JSON schema introspection (`get_help_dict`, `format_help_json`, `Context.get_help_json`) with safe `Enum`/`Path`/callable serialization and recursive `Group` traversal |
| `04` | `click-04-layered-default-map` | `click.core` | Ordered `default_map_layers` precedence and `"*"` wildcard subcommand inheritance with `UNSET` fallthrough and `lookup_default_source` provenance |
| `05` | `click-05-prompt-retry-guardrails` | `click.termui`, `click.core` | Bounded `max_attempts` and `retry_message` policies in `prompt`/`confirm`, confirmation mismatch accounting, and `Option(..., prompt_max_attempts=...)` forwarding |

## 4. Validation Evidence & Observed Failure Cases Fixed
During initial pipeline verification, three real failure cases were detected and fixed automatically:
1. **Task 01 regression path**: `repos/click/tests/test_types` is a directory rather than `tests/test_types.py`; updated `pass_to_pass_suites` to `tests/test_types` (742 passed, 2 skipped).
2. **Task 03 Click command-name normalization**: Click strips `_cmd` from `def secret_cmd()`, registering the subcommand as `secret`; updated the decorator to `@root.command("secret-cmd", hidden=True)`.
3. **Task 04 parameter storage key**: `@click.option("--format", "fmt")` binds to parameter name `fmt` rather than `format`; updated the `default_map` test payload to key `fmt`.

After fixes, full re-execution (`python -m factory pipeline`) achieved:
- **5 / 5 tasks valid (`all_matrix_valid = true`)**: every task scored **`0.0`** under `nop` (all feature tests fail, all targeted regression suites pass) and **`1.0`** under `oracle` (all feature tests and regression suites pass).
- **15 / 15 mutants killed (`mutation_kill_rate = 1.0`)**: 3/3 mutants killed per task across all 5 tasks.

## 5. Declared Tools, Models & Environment Notes
- **Target Framework**: `harbor==0.25.0`, `pytest==9.2.0`, `flit_core==4.2.0`, `git` (`2.53.0`).
- **Task Factory Synthesis**: Deterministic AST-grounded blueprints (`deterministic-ast`) with optional `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` synthesis hook.
- **Docker Note**: Local `harbor lint` and `TaskConfig` schema validation were executed directly via `harbor==0.25.0`; isolated worktree validation mirrors Harbor's `/tests/grader.py` inside clean `git archive` snapshots because a local Docker daemon is not running on this Windows host. Live `harbor run` container runs can be executed directly on any machine with Docker running using the commands in `README.md`.
