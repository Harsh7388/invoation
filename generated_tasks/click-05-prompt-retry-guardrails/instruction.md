# Add `max_attempts` and `retry_message` Guardrails to Prompts

## Background
`click.prompt()` and `click.confirm()` currently loop indefinitely when a user enters invalid
values or mismatched confirmation inputs. Automated or security-sensitive CLIs often need a
bounded number of retry attempts and custom retry feedback.

## Requirements
Add `max_attempts: int | None = None` and `retry_message: str | None = None` to `click.prompt`
and `click.confirm` in `click.termui`, and expose `prompt_max_attempts: int | None = None` on
`click.Option` in `click.core`.

### 1. `click.prompt(...)`
- Accept `max_attempts: int | None = None` and `retry_message: str | None = None`.
- If `max_attempts is not None and max_attempts < 1`, raise `ValueError("'max_attempts' must be at least 1.")`
  immediately before prompting.
- Count each failed `value_proc` conversion AND each mismatched `confirmation_prompt` pair as one
  failed attempt.
- When an attempt fails and attempts remain (`attempts < max_attempts` or `max_attempts is None`):
  - Print the existing error message, and if `retry_message` is set, echo it to `err=err` (supporting
    optional `{attempt}` and `{max_attempts}` format placeholders when present).
- When `max_attempts` is reached, raise `UsageError(f"Exceeded maximum prompt attempts ({max_attempts}).")`.

### 2. `click.confirm(...)`
- Accept `max_attempts: int | None = None` and `retry_message: str | None = None`.
- Validate `max_attempts >= 1` (else `ValueError`).
- Count each invalid response (not `y`/`yes`/`n`/`no` or empty with `default=None`) against
  `max_attempts`, echoing `retry_message` if set while attempts remain, and raising
  `UsageError(f"Exceeded maximum prompt attempts ({max_attempts}).")` when exhausted.

### 3. `click.Option(..., prompt_max_attempts=...)`
- `Option.__init__` accepts `prompt_max_attempts: int | None = None`, validates `>= 1` in
  `Option._validate`, and forwards it to `confirm(..., max_attempts=...)` and
  `prompt(..., max_attempts=...)` inside `Option.prompt_for_value`.

## Acceptance Criteria
- All existing Click termui/prompt/option tests pass without regressions.
- Valid inputs succeed within `max_attempts`; exceeding `max_attempts` raises `UsageError` (CLI exit
  code 2).
- `confirmation_prompt` mismatches count toward `max_attempts`.
