# Add `default_map_layers` and Wildcard (`"*"`) Subcommand Inheritance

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
