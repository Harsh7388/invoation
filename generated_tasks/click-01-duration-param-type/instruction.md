# Add `click.Duration` Parameter Type and `click.DURATION` Singleton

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
