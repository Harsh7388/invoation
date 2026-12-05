# Add Structured JSON Command & Group Help Introspection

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
