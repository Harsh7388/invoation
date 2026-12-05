# Click Task Factory — Innodata AI Hackathon (Track 1)

**Team `HVM7388`** · Harsh Vardhan Maurya (Leader), Nishant Singh, Hemansh Verma, Priyanshu Gupta

Automated Harbor `v0.25.x` coding task factory targeting **`pallets/click`** (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

## Quick Start

### 1. Environment Setup
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e repos/click --no-build-isolation
```

*(If `repos/click` is not cloned yet:)*
```powershell
git clone https://github.com/pallets/click.git repos/click
git -C repos/click checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

### 2. Run the Full Automated Pipeline
Generates all 5 Harbor task packages, validates `nop` (`0.0`) and `oracle` (`1.0`) passes, and runs 15 mutation tests across the generated feature suites:

```powershell
.\.venv\Scripts\python.exe -m factory pipeline
```

Subcommands are also available individually:
- `python -m factory generate` — Inspect clean commit via `git` + `ast` and emit `generated_tasks/`
- `python -m factory validate` — Run isolated `nop` and `oracle` checks (`validation_artifacts/validation_report.json`)
- `python -m factory mutate` — Run deliberate code mutants against feature tests (`validation_artifacts/mutation_report.json`)
- `python -m factory serve` — Launch the local Task Factory Inspector web UI at `http://127.0.0.1:8420`

### 3. Run Harbor `0.25.x` CLI Validation (Requires Docker Daemon)
```powershell
harbor lint generated_tasks/click-01-duration-param-type
harbor run -p generated_tasks/click-01-duration-param-type -a nop -k 1 -o validation_artifacts/harbor_nop --no-delete -y
harbor run -p generated_tasks/click-01-duration-param-type -a oracle -k 1 -o validation_artifacts/harbor_oracle --no-delete -y
```

### 4. Optional Live LLM Synthesis Configuration
Set any supported provider environment variable before running the pipeline:
- `GEMINI_API_KEY` (optional `TASK_FACTORY_MODEL`, defaults to `gemini-2.5-flash`)
- `OPENAI_API_KEY` (optional `TASK_FACTORY_MODEL`, defaults to `gpt-4.1-mini`)
- `ANTHROPIC_API_KEY` (optional `TASK_FACTORY_MODEL`, defaults to `claude-sonnet-4-20250514`)

When no API key is set, the factory executes in deterministic AST-grounded synthesis mode for 100% repeatable evaluation.

## Directory Layout
- `factory/` — Automated repository analyzer, 5-axis feature blueprints, Harbor emitter, `nop`/`oracle` validator, mutator, and web server
- `generated_tasks/` — Five Harbor `v0.25.x` task packages (`instruction.md`, `solution/`, `tests/`, `environment/Dockerfile`, `task.toml`)
- `validation_artifacts/` — Machine-readable `validation_report.json` and `mutation_report.json`
- `web/` — Bespoke editorial Task Factory Inspector frontend
- `docs/TECHNICAL_REPORT.md` — Architecture decisions, variation strategy, model declarations, and validation methodology
