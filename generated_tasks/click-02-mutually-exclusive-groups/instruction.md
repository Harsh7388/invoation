# Add `conflict_group` Mutually Exclusive Option Support

## Background
Click commands frequently expose mutually exclusive output or mode options (for example,
`--json` vs `--yaml`, or `--stdin` vs `--file`). Currently, developers must write boilerplate
inside callbacks or custom `Option` subclasses to detect conflicting selections.

## Requirements
Add first-class `conflict_group: str | None = None` support to `click.Option` in `click.core`.

### 1. Definition & Validation (`Option`)
- `Option.__init__` accepts `conflict_group: str | None = None` and stores `self.conflict_group`.
- `Option._validate` must raise `TypeError("'required' is not valid with 'conflict_group'.")` if
  an option specifies both `required=True` and a non-`None` `conflict_group`.
- `Option.to_info_dict()` includes `"conflict_group": self.conflict_group`.
- `Option.get_help_record(ctx)` displays `mutually exclusive: <group>` in the bracketed option
  metadata suffix (alongside `default:`, `env var:`, etc.) whenever `self.conflict_group` is set.

### 2. Runtime Conflict Enforcement (`Command.parse_args`)
- During `Command.parse_args(ctx, args)`, after all parameters have been processed, check each
  named `conflict_group` present on the command's options (unless `ctx.resilient_parsing` is `True`).
- An option is considered explicitly supplied in its `conflict_group` if its
  `ctx.get_parameter_source(param.name)` is `ParameterSource.COMMANDLINE` or
  `ParameterSource.ENVIRONMENT`.
- Options whose source is `ParameterSource.DEFAULT`, `ParameterSource.DEFAULT_MAP`, or `None` must
  NOT count as conflicting with an explicitly supplied sibling.
- Passing the *same* option multiple times (e.g. `multiple=True` or repeated flag) must NOT
  conflict with itself.
- If two or more distinct options in the same `conflict_group` are explicitly supplied, raise
  `UsageError` via `ctx.fail(...)` naming the conflicting option flags (e.g.
  `"'--json' is mutually exclusive with '--yaml'."`).

## Acceptance Criteria
- All existing Click tests continue to pass without regressions.
- Mutually exclusive pairs and 3+ option groups fail with exit code 2 and clear usage messages.
- `default` and `default_map` values on inactive siblings do not trigger false conflicts.
- `resilient_parsing=True` (including `--help` and shell completion) bypasses conflict errors.
