"""Five substantively distinct feature blueprints for pallets/click (8.5.1)."""

from __future__ import annotations

from .config import TaskBlueprint


def get_blueprints() -> list[TaskBlueprint]:
    """Return all five variation-axis blueprints targeting distinct Click subsystems."""
    return [
        _task_01_duration(),
        _task_02_conflict_groups(),
        _task_03_json_help(),
        _task_04_layered_default_map(),
        _task_05_prompt_retry_guardrails(),
    ]


def _task_01_duration() -> TaskBlueprint:
    instruction_md = """# Add `click.Duration` Parameter Type and `click.DURATION` Singleton

## Background
`click.types` provides typed parameter converters such as `DateTime`, `IntRange`, and `UUID`,
but CLI tools accepting timeout, TTL, or polling intervals currently have to hand-roll string
parsing into `datetime.timedelta`.

## Requirements
Implement a `Duration` parameter type in `click.types` and export both `Duration` and a default
singleton `DURATION = Duration()` from `click` (`click/__init__.py`) and `click.types`.

### 1. Input Parsing (`Duration.convert`)
- Accept an existing `datetime.timedelta` instance directly (still subject to range bounds).
- Accept non-boolean `int` or `float` values as seconds (`timedelta(seconds=value)`). Reject `bool`
  values (`True`/`False`).
- Accept human-readable duration strings composed of one or more `<number><unit>` tokens with
  optional whitespace between tokens (e.g. `"500ms"`, `"30s"`, `"1m30s"`, `"2h 15m"`, `"1.5d"`).
- Supported case-insensitive units:
  - `w`: weeks
  - `d`: days
  - `h`: hours
  - `m`: minutes
  - `s`: seconds
  - `ms`: milliseconds
  - `us`: microseconds
- Support an optional leading `+` or `-` sign on string inputs. Negative durations (whether from a
  string like `"-5s"`, negative numbers, or negative `timedelta`) must fail via `self.fail(...)`
  unless `allow_negative=True`.
- Reject empty/whitespace-only strings, unknown units, trailing invalid characters, and duplicate
  units within the same string (e.g. `"1h2h"` must fail, not silently sum).

### 2. Range Constraints & Introspection
- `Duration.__init__(self, min: timedelta | None = None, max: timedelta | None = None, min_open: bool = False, max_open: bool = False, allow_negative: bool = False)`
- Enforce `min` and `max` bounds (exclusive when `min_open=True` / `max_open=True`, inclusive
  otherwise). Out-of-range values must fail via `self.fail(...)` with a readable range description.
- `name = "duration"`, `get_metavar(...)` returns `"DURATION"`, `to_info_dict()` includes
  `min`, `max`, `min_open`, `max_open`, and `allow_negative`, and `_describe_range()` formats the
  active bounds consistently with Click's range types (exposed in `Option.get_help_extra`).

## Acceptance Criteria
- All existing Click tests continue to pass without regressions.
- `click.Duration` and `click.DURATION` work both directly and inside `@click.option(..., type=...)`.
- Compound strings, numeric seconds, `timedelta` passthroughs, duplicate/invalid units, negative
  guards, open/closed bounds, and `to_info_dict()` behave as specified.
"""

    types_import_old = """import typing as t
import uuid
from datetime import datetime"""
    types_import_new = """import re
import typing as t
import uuid
from datetime import datetime
from datetime import timedelta"""

    types_class_old = """    def __repr__(self) -> str:
        return "DateTime"


class _NumberParamTypeBase("""
    types_class_new = """    def __repr__(self) -> str:
        return "DateTime"


class DurationInfoDict(ParamTypeInfoDict):
    min: str | None
    max: str | None
    min_open: bool
    max_open: bool
    allow_negative: bool


class Duration(ParamType[timedelta]):
    \"\"\"Converts duration strings, numbers of seconds, or ``timedelta``
    objects into ``datetime.timedelta`` values with optional range bounds.
    \"\"\"

    name = "duration"
    _TOKEN_RE = re.compile(r"(\\d+(?:\\.\\d+)?)(ms|us|[wdhms])")
    _UNIT_MAP: t.ClassVar[dict[str, str]] = {
        "w": "weeks",
        "d": "days",
        "h": "hours",
        "m": "minutes",
        "s": "seconds",
        "ms": "milliseconds",
        "us": "microseconds",
    }

    min: timedelta | None
    max: timedelta | None
    min_open: bool
    max_open: bool
    allow_negative: bool

    def __init__(
        self,
        min: timedelta | None = None,
        max: timedelta | None = None,
        min_open: bool = False,
        max_open: bool = False,
        allow_negative: bool = False,
    ) -> None:
        self.min = min
        self.max = max
        self.min_open = min_open
        self.max_open = max_open
        self.allow_negative = allow_negative

    def to_info_dict(self) -> DurationInfoDict:
        return {
            "min": str(self.min) if self.min is not None else None,
            "max": str(self.max) if self.max is not None else None,
            "min_open": self.min_open,
            "max_open": self.max_open,
            "allow_negative": self.allow_negative,
            **super().to_info_dict(),
        }

    def get_metavar(self, param: Parameter, ctx: Context) -> str:
        return "DURATION"

    def _describe_range(self) -> str:
        if self.min is None and self.max is None:
            return ""
        if self.min is None:
            op = "<" if self.max_open else "<="
            return f"x {op} {self.max}"
        if self.max is None:
            op = ">" if self.min_open else ">="
            return f"x {op} {self.min}"
        left = "<" if self.min_open else "<="
        right = "<" if self.max_open else "<="
        return f"{self.min} {left} x {right} {self.max}"

    def _parse_string(
        self, raw: str, param: Parameter | None, ctx: Context | None
    ) -> timedelta:
        text = raw.strip().lower()
        if not text:
            self.fail(f"{raw!r} is not a valid duration.", param, ctx)

        sign = 1
        if text[0] in ("+", "-"):
            if text[0] == "-":
                sign = -1
            text = text[1:].strip()

        compact = re.sub(r"\\s+", "", text)
        if not compact:
            self.fail(f"{raw!r} is not a valid duration.", param, ctx)

        pos = 0
        seen_units: set[str] = set()
        kwargs: dict[str, float] = {}
        for match in self._TOKEN_RE.finditer(compact):
            if match.start() != pos:
                self.fail(f"{raw!r} is not a valid duration.", param, ctx)
            num_str, unit = match.group(1), match.group(2)
            if unit in seen_units:
                self.fail(
                    f"Duplicate unit {unit!r} in duration {raw!r}.", param, ctx
                )
            seen_units.add(unit)
            kwargs[self._UNIT_MAP[unit]] = float(num_str)
            pos = match.end()

        if pos != len(compact) or not seen_units:
            self.fail(f"{raw!r} is not a valid duration.", param, ctx)

        return timedelta(**kwargs) * sign

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> timedelta:
        import operator

        if isinstance(value, bool):
            self.fail(f"{value!r} is not a valid duration.", param, ctx)

        if isinstance(value, timedelta):
            rv = value
        elif isinstance(value, (int, float)):
            rv = timedelta(seconds=float(value))
        elif isinstance(value, str):
            rv = self._parse_string(value, param, ctx)
        else:
            self.fail(f"{value!r} is not a valid duration.", param, ctx)

        if not self.allow_negative and rv < timedelta(0):
            self.fail(
                f"Duration {rv} cannot be negative.", param, ctx
            )

        lt_min = self.min is not None and (
            operator.le if self.min_open else operator.lt
        )(rv, self.min)
        gt_max = self.max is not None and (
            operator.ge if self.max_open else operator.gt
        )(rv, self.max)

        if lt_min or gt_max:
            self.fail(
                f"{rv} is not in the range {self._describe_range()}.",
                param,
                ctx,
            )

        return rv

    def __repr__(self) -> str:
        return "DURATION"


class _NumberParamTypeBase("""

    types_singleton_old = """#: A UUID parameter.
UUID: t.Final[UUIDParameterType] = UUIDParameterType()"""
    types_singleton_new = """#: A UUID parameter.
UUID: t.Final[UUIDParameterType] = UUIDParameterType()

#: A duration parameter producing ``datetime.timedelta``.
DURATION: t.Final[Duration] = Duration()"""

    init_old = """from .types import DateTime as DateTime
from .types import File as File"""
    init_new = """from .types import DateTime as DateTime
from .types import DURATION as DURATION
from .types import Duration as Duration
from .types import File as File"""

    core_range_old = """        if (
            isinstance(self.type, types._NumberRangeBase)
            # skip count with default range type
            and not (self.count and self.type.min == 0 and self.type.max is None)
        ):
            range_str = self.type._describe_range()

            if range_str:
                extra["range"] = range_str"""
    core_range_new = """        if (
            isinstance(self.type, (types._NumberRangeBase, types.Duration))
            # skip count with default range type
            and not (self.count and self.type.min == 0 and self.type.max is None)
        ):
            range_str = self.type._describe_range()

            if range_str:
                extra["range"] = range_str"""

    test_code = '''from datetime import timedelta
import pytest
import click


def test_duration_parsing_compounds_and_units():
    d = click.DURATION
    assert d.convert("500ms", None, None) == timedelta(milliseconds=500)
    assert d.convert("250us", None, None) == timedelta(microseconds=250)
    assert d.convert("1m30s", None, None) == timedelta(minutes=1, seconds=30)
    assert d.convert("1w 2d 3h", None, None) == timedelta(weeks=1, days=2, hours=3)
    assert d.convert("1.5H", None, None) == timedelta(hours=1, minutes=30)
    assert d.convert(12.5, None, None) == timedelta(seconds=12.5)
    assert d.convert(timedelta(seconds=42), None, None) == timedelta(seconds=42)


def test_duration_rejects_invalid_and_duplicate_units():
    d = click.DURATION
    for bad in ("", "   ", "ms", "10y", "1h2h", "10s!", True, False):
        with pytest.raises(click.BadParameter):
            d.convert(bad, None, None)


def test_duration_negative_guard_and_allow_negative():
    with pytest.raises(click.BadParameter):
        click.DURATION.convert("-5s", None, None)
    with pytest.raises(click.BadParameter):
        click.DURATION.convert(-3, None, None)

    signed = click.Duration(allow_negative=True)
    assert signed.convert("-1m30s", None, None) == timedelta(minutes=-1, seconds=-30)
    assert signed.convert("+15s", None, None) == timedelta(seconds=15)


def test_duration_bounds_open_closed_and_cli(runner):
    bounded = click.Duration(
        min=timedelta(seconds=5),
        max=timedelta(minutes=1),
        min_open=True,
        max_open=False,
    )
    with pytest.raises(click.BadParameter):
        bounded.convert("5s", None, None)
    assert bounded.convert("6s", None, None) == timedelta(seconds=6)
    assert bounded.convert("1m", None, None) == timedelta(minutes=1)
    with pytest.raises(click.BadParameter):
        bounded.convert("61s", None, None)

    @click.command()
    @click.option("--timeout", type=bounded, default="30s", help="Timeout window.")
    def cmd(timeout):
        click.echo(str(int(timeout.total_seconds())))

    res = runner.invoke(cmd, ["--timeout", "45s"])
    assert res.exit_code == 0
    assert res.output.strip() == "45"

    help_res = runner.invoke(cmd, ["--help"])
    assert "DURATION" in help_res.output
    assert "0:00:05 < x <= 0:01:00" in help_res.output

    info = bounded.to_info_dict()
    assert info["min_open"] is True
    assert info["max_open"] is False
    assert info["allow_negative"] is False
'''

    return TaskBlueprint(
        task_id="click-01-duration-param-type",
        index="01",
        title="Duration Parameter Type & Bounds Algebra",
        variation_axis="Parameter Type Parsing & Range Validation",
        subsystem="click.types",
        target_files=("src/click/types.py", "src/click/__init__.py", "src/click/core.py"),
        difficulty="medium",
        summary="Introduce click.Duration / click.DURATION parsing compound timedelta strings with open/closed bounds and help-range integration.",
        instruction_md=instruction_md,
        file_edits={
            "src/click/types.py": [
                (types_import_old, types_import_new),
                (types_class_old, types_class_new),
                (types_singleton_old, types_singleton_new),
            ],
            "src/click/__init__.py": [(init_old, init_new)],
            "src/click/core.py": [(core_range_old, core_range_new)],
        },
        test_filename="tests/test_duration_param_type.py",
        test_code=test_code,
        fail_to_pass=(
            "tests/test_duration_param_type.py::test_duration_parsing_compounds_and_units",
            "tests/test_duration_param_type.py::test_duration_rejects_invalid_and_duplicate_units",
            "tests/test_duration_param_type.py::test_duration_negative_guard_and_allow_negative",
            "tests/test_duration_param_type.py::test_duration_bounds_open_closed_and_cli",
        ),
        pass_to_pass_suites=("tests/test_types", "tests/test_options.py"),
        mutants=(
            {
                "id": "M01-skip-negative-guard",
                "file": "src/click/types.py",
                "description": "Disable allow_negative rejection check",
                "target": "if not self.allow_negative and rv < timedelta(0):",
                "replacement": "if False and not self.allow_negative and rv < timedelta(0):",
            },
            {
                "id": "M02-allow-duplicate-units",
                "file": "src/click/types.py",
                "description": "Allow duplicate duration units like 1h2h",
                "target": "if unit in seen_units:",
                "replacement": "if False and unit in seen_units:",
            },
            {
                "id": "M03-open-bound-inclusive",
                "file": "src/click/types.py",
                "description": "Ignore min_open exclusive boundary",
                "target": "operator.le if self.min_open else operator.lt",
                "replacement": "operator.lt",
            },
        ),
    )


def _task_02_conflict_groups() -> TaskBlueprint:
    instruction_md = """# Add `conflict_group` Mutually Exclusive Option Support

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
"""

    parse_old = """        for param in iter_params_for_processing(param_order, self.get_params(ctx)):
            _, args = param.handle_parse_result(ctx, opts, args)

        # We now have all parameters' values into `ctx.params`, but the data may contain"""

    parse_new = """        for param in iter_params_for_processing(param_order, self.get_params(ctx)):
            _, args = param.handle_parse_result(ctx, opts, args)

        if not ctx.resilient_parsing:
            grouped: dict[str, list[Option]] = {}
            for param in self.get_params(ctx):
                if isinstance(param, Option) and param.conflict_group is not None:
                    src = ctx.get_parameter_source(param.name) if param.name else None
                    if src in (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT):
                        grouped.setdefault(param.conflict_group, []).append(param)

            for group_name, active in grouped.items():
                if len(active) > 1:
                    labels = [
                        p.opts[0] if p.opts else (p.name or "<option>") for p in active
                    ]
                    if len(labels) == 2:
                        ctx.fail(
                            f"{labels[0]!r} is mutually exclusive with {labels[1]!r}."
                        )
                    joined = ", ".join(repr(lbl) for lbl in labels)
                    ctx.fail(
                        f"Options {joined} in conflict group {group_name!r} are mutually exclusive."
                    )

        # We now have all parameters' values into `ctx.params`, but the data may contain"""

    opt_attr_old = """    show_choices: bool
    show_envvar: bool

    def __init__(
        self,
        param_decls: cabc.Sequence[str] | None = None,
        show_default: bool | str | None = None,
        prompt: bool | str = False,
        confirmation_prompt: bool | str = False,
        prompt_required: bool = True,
        hide_input: bool = False,
        is_flag: bool | None = None,
        flag_value: t.Any = UNSET,
        multiple: bool = False,
        count: bool = False,
        allow_from_autoenv: bool = True,
        type: types.ParamType[t.Any] | t.Any | None = None,
        help: str | None = None,
        hidden: bool = False,
        show_choices: bool = True,
        show_envvar: bool = False,
        deprecated: bool | str = False,
        **attrs: t.Any,
    ) -> None:"""

    opt_attr_new = """    show_choices: bool
    show_envvar: bool
    conflict_group: str | None

    def __init__(
        self,
        param_decls: cabc.Sequence[str] | None = None,
        show_default: bool | str | None = None,
        prompt: bool | str = False,
        confirmation_prompt: bool | str = False,
        prompt_required: bool = True,
        hide_input: bool = False,
        is_flag: bool | None = None,
        flag_value: t.Any = UNSET,
        multiple: bool = False,
        count: bool = False,
        allow_from_autoenv: bool = True,
        type: types.ParamType[t.Any] | t.Any | None = None,
        help: str | None = None,
        hidden: bool = False,
        show_choices: bool = True,
        show_envvar: bool = False,
        deprecated: bool | str = False,
        conflict_group: str | None = None,
        **attrs: t.Any,
    ) -> None:"""

    opt_assign_old = """        self.show_choices = show_choices
        self.show_envvar = show_envvar

        # Phase 5: validate. Raises on illegal kwarg combinations."""

    opt_assign_new = """        self.show_choices = show_choices
        self.show_envvar = show_envvar
        self.conflict_group = conflict_group

        # Phase 5: validate. Raises on illegal kwarg combinations."""

    opt_val_old = """        if self.count:
            if self.multiple:
                raise TypeError("'count' is not valid with 'multiple'.")
            if self.is_flag:
                raise TypeError("'count' is not valid with 'is_flag'.")"""

    opt_val_new = """        if self.conflict_group is not None and self.required:
            raise TypeError("'required' is not valid with 'conflict_group'.")
        if self.count:
            if self.multiple:
                raise TypeError("'count' is not valid with 'multiple'.")
            if self.is_flag:
                raise TypeError("'count' is not valid with 'is_flag'.")"""

    opt_info_old = """            count=self.count,
            hidden=self.hidden,
        )"""

    opt_info_new = """            count=self.count,
            hidden=self.hidden,
            conflict_group=self.conflict_group,
        )"""

    opt_help_old = """        if "required" in extra:
            extra_items.append(_(extra["required"]))"""

    opt_help_new = """        if self.conflict_group is not None:
            extra_items.append(f"mutually exclusive: {self.conflict_group}")
        if "required" in extra:
            extra_items.append(_(extra["required"]))"""

    test_code = '''import pytest
import click


def test_mutually_exclusive_cli_and_env_conflicts(runner):
    @click.command()
    @click.option("--json-out", is_flag=True, conflict_group="fmt", help="JSON output")
    @click.option("--yaml-out", is_flag=True, conflict_group="fmt", help="YAML output")
    @click.option("--toml-out", is_flag=True, conflict_group="fmt", envvar="USE_TOML")
    def export(json_out, yaml_out, toml_out):
        click.echo(f"{json_out}:{yaml_out}:{toml_out}")

    ok = runner.invoke(export, ["--json-out"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "True:False:False"

    bad_pair = runner.invoke(export, ["--json-out", "--yaml-out"])
    assert bad_pair.exit_code == 2
    assert "--json-out" in bad_pair.output
    assert "--yaml-out" in bad_pair.output

    bad_env = runner.invoke(export, ["--json-out"], env={"USE_TOML": "1"})
    assert bad_env.exit_code == 2
    assert "--json-out" in bad_env.output

    bad_triple = runner.invoke(export, ["--json-out", "--yaml-out", "--toml-out"])
    assert bad_triple.exit_code == 2
    assert "fmt" in bad_triple.output


def test_conflict_group_ignores_defaults_and_repeated_same_option(runner):
    @click.command()
    @click.option("--tag", multiple=True, conflict_group="source")
    @click.option("--branch", default="main", conflict_group="source")
    def deploy(tag, branch):
        click.echo(f"tags={tag},branch={branch}")

    # Repeated same option must not conflict with itself; default on sibling must not conflict
    res = runner.invoke(deploy, ["--tag", "v1", "--tag", "v2"])
    assert res.exit_code == 0
    assert "tags=('v1', 'v2'),branch=main" in res.output

    # Explicit default_map on inactive sibling must not conflict with CLI choice
    res_map = runner.invoke(deploy, ["--tag", "v3"], default_map={"branch": "dev"})
    assert res_map.exit_code == 0


def test_conflict_group_help_validation_and_resilient_parsing(runner):
    with pytest.raises(TypeError):
        click.Option(["--alpha"], required=True, conflict_group="grp")

    @click.command()
    @click.option("--alpha", is_flag=True, conflict_group="mode", help="Alpha mode")
    @click.option("--beta", is_flag=True, conflict_group="mode", help="Beta mode")
    def cli(alpha, beta):
        pass

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "mutually exclusive: mode" in help_res.output

    with cli.make_context("cli", ["--alpha", "--beta"], resilient_parsing=True) as ctx:
        assert ctx.params["alpha"] is True
        assert ctx.params["beta"] is True
        assert cli.params[0].to_info_dict()["conflict_group"] == "mode"
'''

    return TaskBlueprint(
        task_id="click-02-mutually-exclusive-groups",
        index="02",
        title="Mutually Exclusive Option Conflict Groups",
        variation_axis="Cross-Parameter Constraint Graph & Parser Rules",
        subsystem="click.core",
        target_files=("src/click/core.py",),
        difficulty="medium-hard",
        summary="Add conflict_group support to click.Option and enforce parameter-source-aware exclusivity in Command.parse_args.",
        instruction_md=instruction_md,
        file_edits={
            "src/click/core.py": [
                (parse_old, parse_new),
                (opt_attr_old, opt_attr_new),
                (opt_assign_old, opt_assign_new),
                (opt_val_old, opt_val_new),
                (opt_info_old, opt_info_new),
                (opt_help_old, opt_help_new),
            ]
        },
        test_filename="tests/test_conflict_groups.py",
        test_code=test_code,
        fail_to_pass=(
            "tests/test_conflict_groups.py::test_mutually_exclusive_cli_and_env_conflicts",
            "tests/test_conflict_groups.py::test_conflict_group_ignores_defaults_and_repeated_same_option",
            "tests/test_conflict_groups.py::test_conflict_group_help_validation_and_resilient_parsing",
        ),
        pass_to_pass_suites=("tests/test_options.py", "tests/test_parser.py"),
        mutants=(
            {
                "id": "M01-conflict-on-default",
                "file": "src/click/core.py",
                "description": "Count DEFAULT parameter sources as active conflicts",
                "target": "if src in (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT):",
                "replacement": "if src in (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT, ParameterSource.DEFAULT):",
            },
            {
                "id": "M02-skip-resilient-guard",
                "file": "src/click/core.py",
                "description": "Enforce conflict checks even under resilient_parsing",
                "target": "if not ctx.resilient_parsing:",
                "replacement": "if True:",
            },
            {
                "id": "M03-allow-required-conflict",
                "file": "src/click/core.py",
                "description": "Skip TypeError when required=True is paired with conflict_group",
                "target": "if self.conflict_group is not None and self.required:",
                "replacement": "if False and self.conflict_group is not None and self.required:",
            },
        ),
    )


def _task_03_json_help() -> TaskBlueprint:
    instruction_md = """# Add Structured JSON Command & Group Help Introspection

## Background
While Click exposes `Command.get_help(ctx)` for terminal text and `to_info_dict(ctx)` for raw
Python dictionaries containing non-JSON-native objects (`Enum`, `Path`, callables, `UNSET`), tools
and IDE integrations need a canonical JSON schema representation of commands and nested groups.

## Requirements
Implement structured JSON help introspection on `Context`, `Command`, and `Group` in `click.core`.

### 1. `Command.get_help_dict(self, ctx: Context, *, include_hidden: bool = False) -> dict[str, t.Any]`
- Returns a JSON-serializable dictionary describing the command:
  - `"name"`: `ctx.info_name or self.name`
  - `"command_path"`: `ctx.command_path`
  - `"help"`: cleaned short/full help text (`self.help` stripped via `inspect.cleandoc` if present, else `None`)
  - `"deprecated"`: `self.deprecated`
  - `"hidden"`: `self.hidden`
  - `"params"`: list of parameter dictionaries for visible parameters (`include_hidden` controls
    inclusion of parameters where `hidden=True`). Each param dict includes `"name"`,
    `"param_type_name"`, `"opts"`, `"secondary_opts"`, `"required"`, `"multiple"`, `"nargs"`,
    `"is_flag"`, `"default"`, `"envvar"`, `"help"`, `"hidden"`, and `"type"` (from `param.type.to_info_dict()`).
- All nested values (such as `Enum` choices, `Path` defaults, callable defaults, tuples, or
  `UNSET`) must be normalized to JSON-safe primitives (`UNSET` -> `None`, `Enum` -> `.name`,
  callable -> `"(dynamic)"`, `PathLike` -> `os.fspath(...)`, tuples/sets -> `list`).

### 2. `Group.get_help_dict(...)`
- Extends `Command.get_help_dict` by adding `"commands"`: an ordered dictionary mapping each
  subcommand name from `self.list_commands(ctx)` to its recursive `subcmd.get_help_dict(sub_ctx, include_hidden=include_hidden)`.
- Hidden subcommands (`subcmd.hidden == True`) are excluded unless `include_hidden=True`.

### 3. JSON String Helpers
- `Command.format_help_json(self, ctx: Context, *, include_hidden: bool = False, indent: int | None = 2) -> str`
- `Context.get_help_json(self, *, include_hidden: bool = False, indent: int | None = 2) -> str`

## Acceptance Criteria
- All existing Click tests pass with zero regressions.
- `json.loads(ctx.get_help_json())` succeeds on commands with `Enum` choices, `Path` defaults,
  dynamic callable defaults, and multi-level nested `Group`s.
- Hidden options and hidden subcommands are omitted by default and included when `include_hidden=True`.
"""

    ctx_help_old = """    def get_help(self) -> str:
        \"\"\"Helper method to get formatted help page for the current
        context and command.
        \"\"\"
        return self.command.get_help(self)"""

    ctx_help_new = """    def get_help(self) -> str:
        \"\"\"Helper method to get formatted help page for the current
        context and command.
        \"\"\"
        return self.command.get_help(self)

    def get_help_json(
        self, *, include_hidden: bool = False, indent: int | None = 2
    ) -> str:
        \"\"\"Return structured JSON help metadata for the current context command.\"\"\"
        return self.command.format_help_json(
            self, include_hidden=include_hidden, indent=indent
        )"""

    cmd_help_old = """    def get_help(self, ctx: Context) -> str:
        \"\"\"Formats the help into a string and returns it.

        Calls :meth:`format_help` internally.
        \"\"\"
        formatter = ctx.make_formatter()
        self.format_help(ctx, formatter)
        return formatter.getvalue().rstrip("\\n")"""

    cmd_help_new = """    @staticmethod
    def _json_safe_value(value: t.Any) -> t.Any:
        if value is UNSET or value is None:
            return None
        if isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, enum.Enum):
            return value.name
        if isinstance(value, os.PathLike):
            return os.fspath(value)
        if callable(value):
            return "(dynamic)"
        if isinstance(value, (list, tuple, set)):
            return [Command._json_safe_value(v) for v in value]
        if isinstance(value, cabc.Mapping):
            return {
                str(k): Command._json_safe_value(v) for k, v in value.items()
            }
        return str(value)

    def get_help_dict(
        self, ctx: Context, *, include_hidden: bool = False
    ) -> dict[str, t.Any]:
        \"\"\"Return a JSON-serializable help schema dictionary for this command.\"\"\"
        params_data: list[dict[str, t.Any]] = []
        for param in self.get_params(ctx):
            is_hidden = bool(getattr(param, "hidden", False))
            if is_hidden and not include_hidden:
                continue
            info = param.to_info_dict()
            params_data.append(
                {
                    "name": param.name,
                    "param_type_name": param.param_type_name,
                    "opts": list(param.opts),
                    "secondary_opts": list(param.secondary_opts),
                    "required": param.required,
                    "multiple": param.multiple,
                    "nargs": param.nargs,
                    "is_flag": bool(info.get("is_flag", False)),
                    "default": self._json_safe_value(info.get("default")),
                    "envvar": self._json_safe_value(param.envvar),
                    "help": inspect.cleandoc(param.help) if param.help else None,
                    "hidden": is_hidden,
                    "type": self._json_safe_value(param.type.to_info_dict()),
                }
            )

        return {
            "name": ctx.info_name or self.name,
            "command_path": ctx.command_path,
            "help": inspect.cleandoc(self.help) if self.help else None,
            "deprecated": self._json_safe_value(self.deprecated),
            "hidden": self.hidden,
            "params": params_data,
        }

    def format_help_json(
        self, ctx: Context, *, include_hidden: bool = False, indent: int | None = 2
    ) -> str:
        \"\"\"Serialize :meth:`get_help_dict` to formatted JSON.\"\"\"
        import json

        return json.dumps(
            self.get_help_dict(ctx, include_hidden=include_hidden),
            indent=indent,
        )

    def get_help(self, ctx: Context) -> str:
        \"\"\"Formats the help into a string and returns it.

        Calls :meth:`format_help` internally.
        \"\"\"
        formatter = ctx.make_formatter()
        self.format_help(ctx, formatter)
        return formatter.getvalue().rstrip("\\n")"""

    grp_help_old = """    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
        info_dict = super().to_info_dict(ctx)"""
    grp_help_new = """    def get_help_dict(
        self, ctx: Context, *, include_hidden: bool = False
    ) -> dict[str, t.Any]:
        data = super().get_help_dict(ctx, include_hidden=include_hidden)
        commands_data: dict[str, t.Any] = {}
        for sub_name in self.list_commands(ctx):
            sub_cmd = self.get_command(ctx, sub_name)
            if sub_cmd is None or (sub_cmd.hidden and not include_hidden):
                continue
            with Context(sub_cmd, info_name=sub_name, parent=ctx) as sub_ctx:
                commands_data[sub_name] = sub_cmd.get_help_dict(
                    sub_ctx, include_hidden=include_hidden
                )
        data["commands"] = commands_data
        return data

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
        info_dict = super().to_info_dict(ctx)"""

    test_code = '''import enum
import json
from pathlib import Path
import click


class FormatMode(enum.Enum):
    FAST = "fast"
    SAFE = "safe"


def test_json_help_handles_enums_paths_callables_and_hidden():
    @click.command()
    @click.option("--mode", type=click.Choice(FormatMode), default=FormatMode.FAST)
    @click.option("--out", type=click.Path(), default=Path("out.json"))
    @click.option("--token", default=lambda: "secret")
    @click.option("--internal", hidden=True, default="dbg")
    def build(mode, out, token, internal):
        """Build artifacts."""

    with click.Context(build, info_name="build") as ctx:
        payload = json.loads(ctx.get_help_json())
        assert payload["name"] == "build"
        assert payload["help"] == "Build artifacts."
        names = [p["name"] for p in payload["params"]]
        assert "mode" in names
        assert "internal" not in names

        mode_entry = next(p for p in payload["params"] if p["name"] == "mode")
        assert mode_entry["default"] == "FAST"
        assert mode_entry["type"]["choices"] == ["FAST", "SAFE"]

        token_entry = next(p for p in payload["params"] if p["name"] == "token")
        assert token_entry["default"] == "(dynamic)"

        full = json.loads(ctx.get_help_json(include_hidden=True, indent=None))
        assert "internal" in [p["name"] for p in full["params"]]


def test_group_json_help_recursive_subcommands():
    @click.group()
    def root():
        """Root CLI."""

    @root.command()
    @click.argument("target")
    def deploy(target):
        """Deploy target."""

    @root.command("secret-cmd", hidden=True)
    def secret_cmd():
        """Hidden admin command."""

    with click.Context(root, info_name="app") as ctx:
        data = root.get_help_dict(ctx)
        assert "commands" in data
        assert list(data["commands"].keys()) == ["deploy"]
        assert data["commands"]["deploy"]["command_path"] == "app deploy"
        assert data["commands"]["deploy"]["params"][0]["name"] == "target"

        with_hidden = root.get_help_dict(ctx, include_hidden=True)
        assert "secret-cmd" in with_hidden["commands"] or "secret_cmd" in with_hidden["commands"]
'''

    return TaskBlueprint(
        task_id="click-03-json-schema-help",
        index="03",
        title="Structured JSON Help & Group Introspection",
        variation_axis="Structured CLI Introspection & Safe Serialization",
        subsystem="click.core",
        target_files=("src/click/core.py",),
        difficulty="medium",
        summary="Add Command.get_help_dict, Command.format_help_json, Group recursive command traversal, and Context.get_help_json.",
        instruction_md=instruction_md,
        file_edits={
            "src/click/core.py": [
                (ctx_help_old, ctx_help_new),
                (cmd_help_old, cmd_help_new),
                (grp_help_old, grp_help_new),
            ]
        },
        test_filename="tests/test_json_help.py",
        test_code=test_code,
        fail_to_pass=(
            "tests/test_json_help.py::test_json_help_handles_enums_paths_callables_and_hidden",
            "tests/test_json_help.py::test_group_json_help_recursive_subcommands",
        ),
        pass_to_pass_suites=("tests/test_formatting.py", "tests/test_info_dict.py"),
        mutants=(
            {
                "id": "M01-leak-hidden-params",
                "file": "src/click/core.py",
                "description": "Include hidden parameters even when include_hidden=False",
                "target": "if is_hidden and not include_hidden:",
                "replacement": "if False and is_hidden and not include_hidden:",
            },
            {
                "id": "M02-skip-group-commands",
                "file": "src/click/core.py",
                "description": "Skip hidden check on Group subcommands",
                "target": "if sub_cmd is None or (sub_cmd.hidden and not include_hidden):",
                "replacement": "if sub_cmd is None:",
            },
            {
                "id": "M03-unsafe-enum-json",
                "file": "src/click/core.py",
                "description": "Do not convert Enum values in _json_safe_value",
                "target": "if isinstance(value, enum.Enum):",
                "replacement": "if False and isinstance(value, enum.Enum):",
            },
        ),
    )


def _task_04_layered_default_map() -> TaskBlueprint:
    instruction_md = """# Add `default_map_layers` and Wildcard (`"*"`) Subcommand Inheritance

## Background
`Context.default_map` currently accepts only a single mapping, and subcommand contexts extract
`parent.default_map.get(info_name)` without supporting layered configuration precedence (such as
CLI profile overrides -> project config -> global defaults) or shared `"*"` subcommand defaults.

## Requirements
Extend `Context` in `click.core` to support `default_map_layers` and wildcard `"*"` subcommand
inheritance while remaining 100% compatible with existing `default_map` usage.

### 1. `Context.__init__` Signature & Propagation
- Add `default_map_layers: cabc.Sequence[cabc.Mapping[str, t.Any]] | None = None` to
  `Context.__init__` and store `self.default_map_layers` as a `list[cabc.Mapping[str, t.Any]]`.
- When constructing a child `Context` (`parent is not None` and `info_name is not None`):
  - Keep existing `default_map = parent.default_map.get(info_name)` resolution when `default_map is None`.
  - If `parent.default_map` also contains a `"*"` mapping (`Mapping`), include it as the first
    inherited fallback layer for the subcommand (so command-specific keys in `default_map[info_name]`
    override `"*"` keys without losing sibling defaults).
  - Propagate each layer `layer` in `parent.default_map_layers` to the child context by adding
    `layer.get(info_name)` (if it is a `Mapping`) followed by `layer.get("*")` (if it is a `Mapping`),
    preserving priority order.

### 2. Layered Lookup & Source Introspection
- Update `Context._default_map_has(name)` and `Context.lookup_default(name, call=True)` so lookups
  check `self.default_map` first, then each mapping in `self.default_map_layers` in order.
- A value equal to `UNSET` in a mapping must be skipped just as `_default_map_has` currently does,
  allowing lower-priority layers to provide a value if a higher layer holds `UNSET`, whereas an
  explicit `None` in a higher layer is treated as a real present value (matching existing Click).
- Add `Context.lookup_default_source(self, name: str) -> tuple[t.Any, int | None]`: returns
  `(value, 0)` when matched in `self.default_map`, `(value, idx + 1)` when matched in
  `self.default_map_layers[idx]`, or `(None, None)` when absent.
- Parameter values resolved from `default_map_layers` must automatically receive
  `ParameterSource.DEFAULT_MAP`.

## Acceptance Criteria
- All existing Click tests (especially `test_defaults.py` and `test_context.py`) pass unchanged.
- Precedence strictly follows: `default_map` > `default_map_layers[0]` > `default_map_layers[1]` > ...
- Subcommands inherit both exact subcommand slices and `"*"` wildcard mappings across layers.
"""

    ctx_sig_old = """        auto_envvar_prefix: str | None = None,
        default_map: cabc.MutableMapping[str, t.Any] | None = None,
        terminal_width: int | None = None,"""

    ctx_sig_new = """        auto_envvar_prefix: str | None = None,
        default_map: cabc.MutableMapping[str, t.Any] | None = None,
        default_map_layers: cabc.Sequence[cabc.Mapping[str, t.Any]] | None = None,
        terminal_width: int | None = None,"""

    ctx_map_old = """        #: A dictionary (-like object) with defaults for parameters.
        if (
            default_map is None
            and info_name is not None
            and parent is not None
            and parent.default_map is not None
        ):
            default_map = parent.default_map.get(info_name)

        self.default_map = default_map"""

    ctx_map_new = """        #: A dictionary (-like object) with defaults for parameters.
        inherited_layers: list[cabc.Mapping[str, t.Any]] = []
        if (
            default_map is None
            and info_name is not None
            and parent is not None
            and parent.default_map is not None
        ):
            default_map = parent.default_map.get(info_name)
            wildcard = parent.default_map.get("*")
            if isinstance(wildcard, cabc.Mapping):
                inherited_layers.append(wildcard)

        if default_map_layers is not None:
            inherited_layers.extend(default_map_layers)
        elif info_name is not None and parent is not None and parent.default_map_layers:
            for layer in parent.default_map_layers:
                sub_layer = layer.get(info_name)
                if isinstance(sub_layer, cabc.Mapping):
                    inherited_layers.append(sub_layer)
                wildcard_layer = layer.get("*")
                if isinstance(wildcard_layer, cabc.Mapping):
                    inherited_layers.append(wildcard_layer)

        self.default_map = default_map
        self.default_map_layers: list[cabc.Mapping[str, t.Any]] = inherited_layers"""

    ctx_lookup_old = """    def _default_map_has(self, name: str | None) -> bool:
        \"\"\"Check if :attr:`default_map` contains a real value for ``name``.

        Returns ``False`` when the key is absent, the map is ``None``,
        ``name`` is ``None``, or the stored value is the internal
        :data:`UNSET` sentinel.
        \"\"\"
        return (
            name is not None
            and self.default_map is not None
            and name in self.default_map
            and self.default_map[name] is not UNSET
        )

    @t.overload
    def lookup_default(
        self, name: str, call: t.Literal[True] = True
    ) -> t.Any | None: ...

    @t.overload
    def lookup_default(
        self, name: str, call: t.Literal[False] = ...
    ) -> t.Any | t.Callable[[], t.Any] | None: ...

    def lookup_default(self, name: str, call: bool = True) -> t.Any | None:
        \"\"\"Get the default for a parameter from :attr:`default_map`.

        :param name: Name of the parameter.
        :param call: If the default is a callable, call it. Disable to
            return the callable instead.

        .. versionchanged:: 8.0
            Added the ``call`` parameter.
        \"\"\"
        if not self._default_map_has(name):
            return None

        # Assert to make the type checker happy.
        assert self.default_map is not None
        value = self.default_map[name]

        if call and callable(value):
            return value()

        return value"""

    ctx_lookup_new = """    def _iter_default_maps(self) -> cabc.Iterator[tuple[int, cabc.Mapping[str, t.Any]]]:
        if self.default_map is not None:
            yield 0, self.default_map
        for idx, layer in enumerate(self.default_map_layers, start=1):
            yield idx, layer

    def lookup_default_source(self, name: str | None) -> tuple[t.Any, int | None]:
        \"\"\"Return ``(value, layer_index)`` for ``name`` across ``default_map`` and layers.\"\"\"
        if name is None:
            return None, None
        for idx, mapping in self._iter_default_maps():
            if name in mapping and mapping[name] is not UNSET:
                return mapping[name], idx
        return None, None

    def _default_map_has(self, name: str | None) -> bool:
        \"\"\"Check if :attr:`default_map` or :attr:`default_map_layers` contains a real value.\"\"\"
        _, idx = self.lookup_default_source(name)
        return idx is not None

    @t.overload
    def lookup_default(
        self, name: str, call: t.Literal[True] = True
    ) -> t.Any | None: ...

    @t.overload
    def lookup_default(
        self, name: str, call: t.Literal[False] = ...
    ) -> t.Any | t.Callable[[], t.Any] | None: ...

    def lookup_default(self, name: str, call: bool = True) -> t.Any | None:
        \"\"\"Get the default for a parameter from :attr:`default_map` or :attr:`default_map_layers`.\"\"\"
        value, idx = self.lookup_default_source(name)
        if idx is None:
            return None

        if call and callable(value):
            return value()

        return value"""

    test_code = '''import click
from click._utils import UNSET


def test_layered_default_map_precedence_and_sources(runner):
    seen = {}

    @click.command()
    @click.option("--host", default="localhost")
    @click.option("--port", type=int, default=8000)
    @click.option("--region", default="us-east-1")
    @click.pass_context
    def serve(ctx, host, port, region):
        seen["host_src"] = ctx.get_parameter_source("host")
        seen["port_src"] = ctx.get_parameter_source("port")
        seen["layer_host"] = ctx.lookup_default_source("host")
        seen["layer_port"] = ctx.lookup_default_source("port")
        seen["layer_region"] = ctx.lookup_default_source("region")
        click.echo(f"{host}:{port}:{region}")

    res = runner.invoke(
        serve,
        [],
        default_map={"host": "override.local", "port": UNSET},
        default_map_layers=[
            {"host": "project.local", "port": 9000},
            {"host": "global.local", "port": 7000, "region": "eu-west-1"},
        ],
    )
    assert res.exit_code == 0
    assert res.output.strip() == "override.local:9000:eu-west-1"
    assert seen["host_src"] == click.ParameterSource.DEFAULT_MAP
    assert seen["port_src"] == click.ParameterSource.DEFAULT_MAP
    assert seen["layer_host"] == ("override.local", 0)
    assert seen["layer_port"] == (9000, 1)
    assert seen["layer_region"] == ("eu-west-1", 2)


def test_group_subcommand_inherits_wildcard_and_layers(runner):
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--format", "fmt", default="text")
    @click.option("--retries", type=int, default=1)
    def sync(fmt, retries):
        click.echo(f"{fmt}:{retries}")

    res = runner.invoke(
        cli,
        ["sync"],
        default_map={
            "*": {"fmt": "json", "retries": 2},
            "sync": {"retries": 5},
        },
        default_map_layers=[
            {"*": {"fmt": "yaml", "retries": 9}},
        ],
    )
    assert res.exit_code == 0
    assert res.output.strip() == "json:5"
'''

    return TaskBlueprint(
        task_id="click-04-layered-default-map",
        index="04",
        title="Layered Default Maps & Wildcard Subcommand Inheritance",
        variation_axis="Hierarchical Configuration & Context Resolution",
        subsystem="click.core",
        target_files=("src/click/core.py",),
        difficulty="medium-hard",
        summary="Support ordered default_map_layers and '*' wildcard fallback inheritance across nested Group contexts.",
        instruction_md=instruction_md,
        file_edits={
            "src/click/core.py": [
                (ctx_sig_old, ctx_sig_new),
                (ctx_map_old, ctx_map_new),
                (ctx_lookup_old, ctx_lookup_new),
            ]
        },
        test_filename="tests/test_layered_default_map.py",
        test_code=test_code,
        fail_to_pass=(
            "tests/test_layered_default_map.py::test_layered_default_map_precedence_and_sources",
            "tests/test_layered_default_map.py::test_group_subcommand_inherits_wildcard_and_layers",
        ),
        pass_to_pass_suites=("tests/test_defaults.py", "tests/test_context.py"),
        mutants=(
            {
                "id": "M01-reverse-layer-order",
                "file": "src/click/core.py",
                "description": "Iterate layers in reverse order breaking precedence",
                "target": "for idx, layer in enumerate(self.default_map_layers, start=1):",
                "replacement": "for idx, layer in enumerate(reversed(self.default_map_layers), start=1):",
            },
            {
                "id": "M02-skip-unset-filter",
                "file": "src/click/core.py",
                "description": "Return UNSET sentinel directly instead of falling through",
                "target": "if name in mapping and mapping[name] is not UNSET:",
                "replacement": "if name in mapping:",
            },
            {
                "id": "M03-drop-wildcard-inheritance",
                "file": "src/click/core.py",
                "description": "Ignore parent default_map '*' wildcard inheritance",
                "target": "if isinstance(wildcard, cabc.Mapping):",
                "replacement": "if False and isinstance(wildcard, cabc.Mapping):",
            },
        ),
    )


def _task_05_prompt_retry_guardrails() -> TaskBlueprint:
    instruction_md = """# Add `max_attempts` and `retry_message` Guardrails to Prompts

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
"""

    prompt_overloads_old = """    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
) -> str: ..."""

    prompt_overloads_new = """    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
    max_attempts: int | None = None,
    retry_message: str | None = None,
) -> str: ..."""

    prompt_overload2_old = """    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
) -> V: ..."""

    prompt_overload2_new = """    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
    max_attempts: int | None = None,
    retry_message: str | None = None,
) -> V: ..."""

    prompt_def_old = """def prompt(
    text: str,
    default: V | str | None = None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type: ParamType[V, str] | type[V] | None = None,
    value_proc: t.Callable[[str], V] | None = None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
) -> V:"""

    prompt_def_new = """def prompt(
    text: str,
    default: V | str | None = None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type: ParamType[V, str] | type[V] | None = None,
    value_proc: t.Callable[[str], V] | None = None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
    max_attempts: int | None = None,
    retry_message: str | None = None,
) -> V:"""

    prompt_loop_old = """    if value_proc is None:
        value_proc = convert_type(type, default)

    prompt = _build_prompt(
        text, prompt_suffix, show_default, default, show_choices, type
    )

    if confirmation_prompt:
        if confirmation_prompt is True:
            confirmation_prompt = _("Repeat for confirmation")

        confirmation_prompt = _build_prompt(confirmation_prompt, prompt_suffix)

    while True:
        while True:
            value = prompt_func(prompt)
            if value:
                break
            elif default is not None:
                # Defaults of any type are accepted and round trip through
                # value_proc like typed input, so the annotation is only
                # accurate for typed input.
                value = t.cast("str", default)
                break
        try:
            result = value_proc(value)
        except UsageError as e:
            message = _mask_hidden_input(e.message, value) if hide_input else e.message
            echo(_("Error: {message}").format(message=message), err=err)
            continue
        if not confirmation_prompt:
            return result
        while True:
            value2 = prompt_func(confirmation_prompt)
            is_empty = not value and not value2
            if value2 or is_empty:
                break
        if value == value2:
            return result
        echo(_("Error: The two entered values do not match."), err=err)"""

    prompt_loop_new = """    if max_attempts is not None and max_attempts < 1:
        raise ValueError("'max_attempts' must be at least 1.")

    if value_proc is None:
        value_proc = convert_type(type, default)

    prompt = _build_prompt(
        text, prompt_suffix, show_default, default, show_choices, type
    )

    if confirmation_prompt:
        if confirmation_prompt is True:
            confirmation_prompt = _("Repeat for confirmation")

        confirmation_prompt = _build_prompt(confirmation_prompt, prompt_suffix)

    attempts = 0
    while True:
        while True:
            value = prompt_func(prompt)
            if value:
                break
            elif default is not None:
                # Defaults of any type are accepted and round trip through
                # value_proc like typed input, so the annotation is only
                # accurate for typed input.
                value = t.cast("str", default)
                break
        try:
            result = value_proc(value)
        except UsageError as e:
            attempts += 1
            message = _mask_hidden_input(e.message, value) if hide_input else e.message
            echo(_("Error: {message}").format(message=message), err=err)
            if max_attempts is not None and attempts >= max_attempts:
                raise UsageError(
                    f"Exceeded maximum prompt attempts ({max_attempts})."
                ) from None
            if retry_message is not None:
                echo(
                    retry_message.format(
                        attempt=attempts, max_attempts=max_attempts
                    ),
                    err=err,
                )
            continue
        if not confirmation_prompt:
            return result
        while True:
            value2 = prompt_func(confirmation_prompt)
            is_empty = not value and not value2
            if value2 or is_empty:
                break
        if value == value2:
            return result
        attempts += 1
        echo(_("Error: The two entered values do not match."), err=err)
        if max_attempts is not None and attempts >= max_attempts:
            raise UsageError(
                f"Exceeded maximum prompt attempts ({max_attempts})."
            )
        if retry_message is not None:
            echo(
                retry_message.format(attempt=attempts, max_attempts=max_attempts),
                err=err,
            )"""

    confirm_old = """def confirm(
    text: str,
    default: bool | None = False,
    abort: bool = False,
    prompt_suffix: str = ": ",
    show_default: bool = True,
    err: bool = False,
) -> bool:"""

    confirm_new = """def confirm(
    text: str,
    default: bool | None = False,
    abort: bool = False,
    prompt_suffix: str = ": ",
    show_default: bool = True,
    err: bool = False,
    max_attempts: int | None = None,
    retry_message: str | None = None,
) -> bool:"""

    confirm_loop_old = """    prompt = _build_prompt(
        text,
        prompt_suffix,
        show_default,
        "y/n" if default is None else ("Y/n" if default else "y/N"),
    )

    while True:
        try:
            value = _readline_prompt(visible_prompt_func, prompt, err).lower().strip()
        except (KeyboardInterrupt, EOFError):
            raise Abort() from None
        if value in ("y", "yes"):
            rv = True
        elif value in ("n", "no"):
            rv = False
        elif default is not None and value == "":
            rv = default
        else:
            echo(_("Error: invalid input"), err=err)
            continue
        break"""

    confirm_loop_new = """    if max_attempts is not None and max_attempts < 1:
        raise ValueError("'max_attempts' must be at least 1.")

    prompt = _build_prompt(
        text,
        prompt_suffix,
        show_default,
        "y/n" if default is None else ("Y/n" if default else "y/N"),
    )

    attempts = 0
    while True:
        try:
            value = _readline_prompt(visible_prompt_func, prompt, err).lower().strip()
        except (KeyboardInterrupt, EOFError):
            raise Abort() from None
        if value in ("y", "yes"):
            rv = True
        elif value in ("n", "no"):
            rv = False
        elif default is not None and value == "":
            rv = default
        else:
            attempts += 1
            echo(_("Error: invalid input"), err=err)
            if max_attempts is not None and attempts >= max_attempts:
                raise UsageError(
                    f"Exceeded maximum prompt attempts ({max_attempts})."
                ) from None
            if retry_message is not None:
                echo(
                    retry_message.format(
                        attempt=attempts, max_attempts=max_attempts
                    ),
                    err=err,
                )
            continue
        break"""

    core_opt_attr_old = """    prompt_required: bool
    hide_input: bool"""
    core_opt_attr_new = """    prompt_required: bool
    prompt_max_attempts: int | None
    hide_input: bool"""

    core_opt_init_old = """        prompt_required: bool = True,
        hide_input: bool = False,"""
    core_opt_init_new = """        prompt_required: bool = True,
        prompt_max_attempts: int | None = None,
        hide_input: bool = False,"""

    core_opt_set_old = """        self.prompt_required = prompt_required
        self.hide_input = hide_input"""
    core_opt_set_new = """        self.prompt_required = prompt_required
        self.prompt_max_attempts = prompt_max_attempts
        self.hide_input = hide_input"""

    core_opt_val_old = """        if deprecated and prompt:
            raise ValueError("`deprecated` options cannot use `prompt`.")"""
    core_opt_val_new = """        if deprecated and prompt:
            raise ValueError("`deprecated` options cannot use `prompt`.")
        if self.prompt_max_attempts is not None and self.prompt_max_attempts < 1:
            raise ValueError("'prompt_max_attempts' must be at least 1.")"""

    core_prompt_call_old = """            return confirm(self.prompt, default)

        # If show_default is given, provide this to `prompt` as well,
        # otherwise we use `prompt`'s default behavior
        prompt_kwargs: t.Any = {}
        if self.show_default is not None:
            prompt_kwargs["show_default"] = self.show_default

        return prompt("""
    core_prompt_call_new = """            return confirm(
                self.prompt, default, max_attempts=self.prompt_max_attempts
            )

        # If show_default is given, provide this to `prompt` as well,
        # otherwise we use `prompt`'s default behavior
        prompt_kwargs: t.Any = {}
        if self.show_default is not None:
            prompt_kwargs["show_default"] = self.show_default
        if self.prompt_max_attempts is not None:
            prompt_kwargs["max_attempts"] = self.prompt_max_attempts

        return prompt("""

    test_code = '''import pytest
import click


def test_prompt_max_attempts_and_retry_message(runner):
    @click.command()
    def ask():
        val = click.prompt(
            "Count",
            type=int,
            max_attempts=2,
            retry_message="Try again ({attempt}/{max_attempts})",
        )
        click.echo(f"got={val}")

    ok = runner.invoke(ask, input="bad\\n42\\n")
    assert ok.exit_code == 0
    assert "Try again (1/2)" in ok.output
    assert "got=42" in ok.output

    fail = runner.invoke(ask, input="bad\\nstill_bad\\n")
    assert fail.exit_code == 2
    assert "Exceeded maximum prompt attempts (2)." in fail.output


def test_prompt_confirmation_mismatch_and_confirm_limits(runner):
    with pytest.raises(ValueError):
        click.prompt("X", max_attempts=0)
    with pytest.raises(ValueError):
        click.confirm("X", max_attempts=-1)

    @click.command()
    def pw():
        secret = click.prompt("Secret", confirmation_prompt=True, max_attempts=2)
        click.echo(secret)

    mismatch_fail = runner.invoke(pw, input="a\\nb\\na\\nc\\n")
    assert mismatch_fail.exit_code == 2
    assert "Exceeded maximum prompt attempts (2)." in mismatch_fail.output

    @click.command()
    @click.option("--port", prompt=True, type=int, prompt_max_attempts=2)
    def opt_cmd(port):
        click.echo(f"port={port}")

    opt_fail = runner.invoke(opt_cmd, input="x\\ny\\n")
    assert opt_fail.exit_code == 2
    assert "Exceeded maximum prompt attempts (2)." in opt_fail.output

    @click.command()
    def conf():
        ans = click.confirm("Proceed?", default=None, max_attempts=2, retry_message="Use y/n")
        click.echo(f"ans={ans}")

    conf_ok = runner.invoke(conf, input="maybe\\nyes\\n")
    assert conf_ok.exit_code == 0
    assert "Use y/n" in conf_ok.output
    assert "ans=True" in conf_ok.output

    conf_fail = runner.invoke(conf, input="maybe\\nnope\\n")
    assert conf_fail.exit_code == 2
'''

    return TaskBlueprint(
        task_id="click-05-prompt-retry-guardrails",
        index="05",
        title="Bounded Prompt & Confirmation Retry Guardrails",
        variation_axis="Interactive Terminal Input Guardrails & Option Forwarding",
        subsystem="click.termui",
        target_files=("src/click/termui.py", "src/click/core.py"),
        difficulty="medium",
        summary="Add max_attempts and retry_message to click.prompt/confirm plus prompt_max_attempts forwarding on Option.",
        instruction_md=instruction_md,
        file_edits={
            "src/click/termui.py": [
                (prompt_overloads_old, prompt_overloads_new),
                (prompt_overload2_old, prompt_overload2_new),
                (prompt_def_old, prompt_def_new),
                (prompt_loop_old, prompt_loop_new),
                (confirm_old, confirm_new),
                (confirm_loop_old, confirm_loop_new),
            ],
            "src/click/core.py": [
                (core_opt_attr_old, core_opt_attr_new),
                (core_opt_init_old, core_opt_init_new),
                (core_opt_set_old, core_opt_set_new),
                (core_opt_val_old, core_opt_val_new),
                (core_prompt_call_old, core_prompt_call_new),
            ],
        },
        test_filename="tests/test_prompt_retry_guardrails.py",
        test_code=test_code,
        fail_to_pass=(
            "tests/test_prompt_retry_guardrails.py::test_prompt_max_attempts_and_retry_message",
            "tests/test_prompt_retry_guardrails.py::test_prompt_confirmation_mismatch_and_confirm_limits",
        ),
        pass_to_pass_suites=("tests/test_termui.py", "tests/test_options.py"),
        mutants=(
            {
                "id": "M01-ignore-max-attempts-prompt",
                "file": "src/click/termui.py",
                "description": "Off-by-one > instead of >= on prompt max_attempts",
                "target": "if max_attempts is not None and attempts >= max_attempts:",
                "replacement": "if max_attempts is not None and attempts > max_attempts:",
            },
            {
                "id": "M02-allow-zero-max-attempts",
                "file": "src/click/termui.py",
                "description": "Allow invalid max_attempts=0 without raising ValueError",
                "target": "if max_attempts is not None and max_attempts < 1:",
                "replacement": "if max_attempts is not None and max_attempts < 0:",
            },
            {
                "id": "M03-drop-option-forwarding",
                "file": "src/click/core.py",
                "description": "Do not forward prompt_max_attempts from Option.prompt_for_value",
                "target": "if self.prompt_max_attempts is not None:",
                "replacement": "if False and self.prompt_max_attempts is not None:",
            },
        ),
    )
