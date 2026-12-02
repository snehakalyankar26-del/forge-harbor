# Feature Request: `Duration` Parameter Type (`click.Duration` & `click.DURATION`)

## Overview
Implement a new built-in parameter type `Duration` in `click.types` (with a singleton instance `DURATION`), and export both `Duration` and `DURATION` from top-level `click`.

## Requirements
1. **Class & Singleton Exports**:
   - Define `Duration(ParamType)` in `click.types` with `name = "duration"`.
   - Define `DURATION = Duration()` in `click.types`.
   - Re-export both `Duration` and `DURATION` in `click.__init__`.

2. **Constructor Parameters**:
   - `min_duration: timedelta | int | float | None = None`: inclusive lower bound (numeric bounds interpreted as seconds).
   - `max_duration: timedelta | int | float | None = None`: inclusive upper bound (numeric bounds interpreted as seconds).
   - `as_seconds: bool = False`: keyword-only flag; when `True`, `convert()` returns `float` total seconds instead of `datetime.timedelta`.
   - `allow_bare_seconds: bool = True`: keyword-only flag; when `True`, bare non-negative numeric strings (e.g., `"30"`, `"1.5"`) or `int`/`float` inputs are interpreted as seconds. When `False`, bare numbers without a unit must fail with `BadParameter`.
   - Raise `ValueError` in `__init__` if both bounds are given and `min_duration > max_duration`. Raise `TypeError` if a bound is an invalid type (such as `bool` or `str`).

3. **Parsing Rules (`convert`)**:
   - Supported units (case-insensitive): `ms` (0.001s), `s` (1s), `m` (60s), `h` (3600s), `d` (86400s), `w` (604800s).
   - Support single values (`"500ms"`, `"30s"`, `"1.5h"`), compound values (`"1h30m15s"`, `"2d 4h 500ms"`), and `datetime.timedelta` passthrough.
   - Reject with `BadParameter` (`self.fail(...)`):
     - Empty or whitespace-only strings.
     - Negative durations (e.g., `"-5s"` or negative numbers).
     - Unknown units, trailing garbage, or duplicate units in a single value (e.g., `"1h2h"`).
     - Values outside `[min_duration, max_duration]`.
   - Note: `ParamType.__call__` continues to return `None` when passed `None`.

4. **Introspection (`to_info_dict`)**:
   - Extend `ParamType.to_info_dict()` to include `min_duration` (float seconds or `None`), `max_duration` (float seconds or `None`), `as_seconds`, and `allow_bare_seconds`.
