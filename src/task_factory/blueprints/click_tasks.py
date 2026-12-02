"""Five orthogonal, AST-verified feature-development blueprints for pallets/click @ 8.5.1."""

from __future__ import annotations

import difflib
from pathlib import Path

from task_factory.models import TaskSpec, VariationAxis


def _apply_replacements(
    source: str, replacements: list[tuple[str, str]], file_label: str
) -> str:
    updated = source
    for target, replacement in replacements:
        count = updated.count(target)
        if count != 1:
            raise RuntimeError(
                f"Expected exactly 1 match in {file_label} for anchor:\n{target[:120]}\nFound: {count}"
            )
        updated = updated.replace(target, replacement, 1)
    return updated


def _build_patch(
    base_repo_dir: Path, edits: dict[str, list[tuple[str, str]]]
) -> str:
    """Compute a standard ``git apply``-compatible unified diff against ``base_repo_dir``."""
    diff_chunks: list[str] = []
    for rel_path, replacements in edits.items():
        orig_text = (base_repo_dir / rel_path).read_text(encoding="utf-8")
        new_text = _apply_replacements(orig_text, replacements, rel_path)
        orig_lines = orig_text.splitlines(keepends=True)
        new_lines = new_text.splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                orig_lines,
                new_lines,
                fromfile=f"a/{rel_path}",
                tofile=f"b/{rel_path}",
            )
        )
        if not diff_lines:
            raise RuntimeError(f"No diff produced for {rel_path}")
        diff_chunks.append(f"diff --git a/{rel_path} b/{rel_path}\n" + "".join(diff_lines))
    return "".join(diff_chunks)


# ---------------------------------------------------------------------------
# Task 1: Cross-Parameter Constraint Graph (mutually_exclusive & requires)
# ---------------------------------------------------------------------------

def _task_001(base_repo_dir: Path, pass_to_pass: list[str]) -> TaskSpec:
    patch = _build_patch(
        base_repo_dir,
        {
            "src/click/core.py": [
                (
                    "        deprecated: bool | str = False,\n        help: str | None = None,\n    ) -> None:",
                    "        deprecated: bool | str = False,\n        help: str | None = None,\n        mutually_exclusive: cabc.Sequence[str] = (),\n        requires: cabc.Sequence[str] = (),\n    ) -> None:",
                ),
                (
                    "        self.deprecated = deprecated\n\n        if help:",
                    "        self.deprecated = deprecated\n        self.mutually_exclusive: tuple[str, ...] = tuple(mutually_exclusive)\n        self.requires: tuple[str, ...] = tuple(requires)\n\n        if self.name and self.name in self.mutually_exclusive:\n            raise ValueError(\n                f\"Parameter {self.name!r} cannot be mutually exclusive with itself.\"\n            )\n        if self.name and self.name in self.requires:\n            raise ValueError(\n                f\"Parameter {self.name!r} cannot require itself.\"\n            )\n        overlap = set(self.mutually_exclusive) & set(self.requires)\n        if overlap:\n            raise ValueError(\n                f\"Parameter {self.name!r} cannot both require and exclude {sorted(overlap)!r}.\"\n            )\n\n        if help:",
                ),
                (
                    "        return {\n            \"name\": self.name,\n            \"param_type_name\": self.param_type_name,\n            \"opts\": self.opts,\n            \"secondary_opts\": self.secondary_opts,\n            \"type\": self.type.to_info_dict(),\n            \"required\": self.required,\n            \"nargs\": self.nargs,\n            \"multiple\": self.multiple,\n            \"default\": self._hide_unset(self.default),\n            \"envvar\": self.envvar,\n            \"help\": self.help,\n        }",
                    "        info_dict: dict[str, t.Any] = {\n            \"name\": self.name,\n            \"param_type_name\": self.param_type_name,\n            \"opts\": self.opts,\n            \"secondary_opts\": self.secondary_opts,\n            \"type\": self.type.to_info_dict(),\n            \"required\": self.required,\n            \"nargs\": self.nargs,\n            \"multiple\": self.multiple,\n            \"default\": self._hide_unset(self.default),\n            \"envvar\": self.envvar,\n            \"help\": self.help,\n        }\n        if self.mutually_exclusive:\n            info_dict[\"mutually_exclusive\"] = list(self.mutually_exclusive)\n        if self.requires:\n            info_dict[\"requires\"] = list(self.requires)\n        return info_dict",
                ),
                (
                    "        ctx.args = args\n        ctx._opt_prefixes.update(parser._opt_prefixes)\n        return args",
                    "        if not ctx.resilient_parsing:\n            self._validate_param_constraints(ctx)\n\n        ctx.args = args\n        ctx._opt_prefixes.update(parser._opt_prefixes)\n        return args\n\n    def _validate_param_constraints(self, ctx: Context) -> None:\n        params = self.get_params(ctx)\n        by_name = {p.name: p for p in params if p.name is not None}\n        explicit_sources = {\n            ParameterSource.COMMANDLINE,\n            ParameterSource.ENVIRONMENT,\n            ParameterSource.PROMPT,\n        }\n\n        def _is_explicit(param_name: str) -> bool:\n            return ctx.get_parameter_source(param_name) in explicit_sources\n\n        def _hint(param_name: str) -> str:\n            p = by_name.get(param_name)\n            if p is not None:\n                return p.get_error_hint(ctx)\n            return repr(param_name)\n\n        for param in params:\n            if param.name is None or not _is_explicit(param.name):\n                continue\n            for other in param.mutually_exclusive:\n                if other in by_name and _is_explicit(other):\n                    raise UsageError(\n                        f\"Illegal usage: {_hint(param.name)} is mutually exclusive with \"\n                        f\"{_hint(other)}.\",\n                        ctx=ctx,\n                    )\n            for req_name in param.requires:\n                req_param = by_name.get(req_name)\n                if req_param is None:\n                    raise UsageError(\n                        f\"Illegal usage: {_hint(param.name)} requires unknown parameter {req_name!r}.\",\n                        ctx=ctx,\n                    )\n                req_val = ctx.params.get(req_name)\n                if req_val is None and not _is_explicit(req_name):\n                    raise UsageError(\n                        f\"Illegal usage: {_hint(param.name)} requires {_hint(req_name)}.\",\n                        ctx=ctx,\n                    )",
                ),
            ]
        },
    )

    instruction = """# Feature Request: Declarative Parameter Constraints (`mutually_exclusive` & `requires`)

## Overview
Add declarative cross-parameter constraint validation to `click.Parameter` (inherited by `Option` and `Argument`) and enforce these constraints during `Command.parse_args`.

## Requirements
1. **Parameter Constructor Arguments**:
   - Extend `click.Parameter.__init__` (and thus `Option` / `@click.option` / `Argument` / `@click.argument` via `**attrs`) to accept two optional keyword arguments:
     - `mutually_exclusive: Sequence[str] = ()`: parameter names that cannot be explicitly supplied together with this parameter.
     - `requires: Sequence[str] = ()`: parameter names that must have a non-missing value (or be explicitly provided) whenever this parameter is explicitly supplied.
   - Store normalized tuples on `self.mutually_exclusive` and `self.requires`.
   - Validate configuration at construction time and raise `ValueError` if:
     - a parameter lists its own `name` in `mutually_exclusive` or `requires`, or
     - a parameter lists the same target name in both `mutually_exclusive` and `requires`.

2. **Runtime Enforcement in `Command.parse_args`**:
   - When `ctx.resilient_parsing` is `False`, validate constraints after all parameters have been parsed and processed.
   - A parameter is considered *explicitly supplied* when its `ParameterSource` (`ctx.get_parameter_source(name)`) is `ParameterSource.COMMANDLINE`, `ParameterSource.ENVIRONMENT`, or `ParameterSource.PROMPT` (values coming solely from `ParameterSource.DEFAULT` or `ParameterSource.DEFAULT_MAP` do **not** trigger conflict or dependency requirements).
   - **Mutually Exclusive Check**: If an explicitly supplied parameter `P` lists `Q` in `P.mutually_exclusive`, and `Q` was also explicitly supplied, raise `click.UsageError` (with `ctx=ctx`) whose message mentions both parameters using their error hints (e.g., `Illegal usage: '--json' is mutually exclusive with '--yaml'.`).
   - **Dependency Check (`requires`)**: If an explicitly supplied parameter `P` lists `R` in `P.requires`:
     - If `R` is not a parameter on the command, raise `click.UsageError` naming `P` and `R`.
     - If `ctx.params.get(R)` is `None` and `R` was not explicitly supplied, raise `click.UsageError` naming both parameters (e.g., `Illegal usage: '--tls' requires '--cert'.`). Note: if `R` has a non-`None` default or `default_map` value, the dependency is satisfied.

3. **Introspection (`Parameter.to_info_dict`)**:
   - Include `"mutually_exclusive"` (as a `list[str]`) and `"requires"` (as a `list[str]`) in `Parameter.to_info_dict()` **only when non-empty**, preserving exact dictionary keys for existing parameters that declare no constraints.

4. **Backward Compatibility**:
   - Existing commands and parameters without `mutually_exclusive` or `requires` must behave identically and pass all existing tests.
"""

    test_code = '''import pytest
import click
from click.testing import CliRunner


def test_mutually_exclusive_conflict_raises_usage_error():
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, mutually_exclusive=["fmt_yaml"])
    @click.option("--yaml", "fmt_yaml", is_flag=True, mutually_exclusive=["fmt_json"])
    def cli(fmt_json, fmt_yaml):
        click.echo(f"{fmt_json}:{fmt_yaml}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--json", "--yaml"])
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output
    assert "--json" in res.output
    assert "--yaml" in res.output


def test_mutually_exclusive_allows_single_option_with_default():
    @click.command()
    @click.option("--fast", is_flag=True, default=False, mutually_exclusive=["thorough"])
    @click.option("--thorough", is_flag=True, default=True)
    def cli(fast, thorough):
        click.echo(f"{fast}:{thorough}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--fast"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:True"


def test_mutually_exclusive_detects_envvar_conflict():
    @click.command()
    @click.option("--token", envvar="API_TOKEN", mutually_exclusive=["keyfile"])
    @click.option("--keyfile", envvar="API_KEYFILE")
    def cli(token, keyfile):
        click.echo(f"{token}:{keyfile}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--keyfile", "/tmp/k"], env={"API_TOKEN": "secret"})
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output


def test_requires_missing_dependency_fails_and_present_succeeds():
    @click.command()
    @click.option("--tls", is_flag=True, requires=["cert"])
    @click.option("--cert", default=None)
    def cli(tls, cert):
        click.echo(f"tls={tls} cert={cert}")

    runner = CliRunner()
    fail_res = runner.invoke(cli, ["--tls"])
    assert fail_res.exit_code == 2
    assert "requires" in fail_res.output
    assert "--cert" in fail_res.output

    ok_res = runner.invoke(cli, ["--tls", "--cert", "server.pem"])
    assert ok_res.exit_code == 0
    assert ok_res.output.strip() == "tls=True cert=server.pem"


def test_requires_satisfied_by_default_map():
    @click.command()
    @click.option("--tls", is_flag=True, requires=["cert"])
    @click.option("--cert", default=None)
    def cli(tls, cert):
        click.echo(f"tls={tls} cert={cert}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--tls"], default_map={"cert": "default.pem"})
    assert res.exit_code == 0
    assert res.output.strip() == "tls=True cert=default.pem"


def test_invalid_constraint_configuration_raises_value_error():
    with pytest.raises(ValueError, match="mutually exclusive with itself"):
        click.Option(["--a"], mutually_exclusive=["a"])

    with pytest.raises(ValueError, match="require itself"):
        click.Option(["--a"], requires=["a"])

    with pytest.raises(ValueError, match="both require and exclude"):
        click.Option(["--a"], mutually_exclusive=["b"], requires=["b"])


def test_to_info_dict_includes_constraints_only_when_set():
    plain = click.Option(["--plain"])
    assert "mutually_exclusive" not in plain.to_info_dict()
    assert "requires" not in plain.to_info_dict()

    constrained = click.Option(["--mode"], mutually_exclusive=["other"], requires=["target"])
    info = constrained.to_info_dict()
    assert info["mutually_exclusive"] == ["other"]
    assert info["requires"] == ["target"]
'''

    f2p = [
        "tests/test_feature_option_conflict_groups.py::test_mutually_exclusive_conflict_raises_usage_error",
        "tests/test_feature_option_conflict_groups.py::test_mutually_exclusive_allows_single_option_with_default",
        "tests/test_feature_option_conflict_groups.py::test_mutually_exclusive_detects_envvar_conflict",
        "tests/test_feature_option_conflict_groups.py::test_requires_missing_dependency_fails_and_present_succeeds",
        "tests/test_feature_option_conflict_groups.py::test_requires_satisfied_by_default_map",
        "tests/test_feature_option_conflict_groups.py::test_invalid_constraint_configuration_raises_value_error",
        "tests/test_feature_option_conflict_groups.py::test_to_info_dict_includes_constraints_only_when_set",
    ]

    return TaskSpec(
        task_id="click-001-option-conflict-groups",
        slug="option-conflict-groups",
        title="Declarative Parameter Conflict & Dependency Constraints",
        variation_axis=VariationAxis.CROSS_PARAM_CONSTRAINTS,
        difficulty="medium",
        target_subsystem="core.Parameter & Command.parse_args",
        target_files=["src/click/core.py"],
        new_public_symbols=["mutually_exclusive", "requires", "_validate_param_constraints"],
        description="Add mutually_exclusive and requires constraint validation on Click Parameters.",
        instruction_md=instruction,
        feature_patch=patch,
        feature_test_filename="test_feature_option_conflict_groups.py",
        feature_test_code=test_code,
        fail_to_pass_tests=f2p,
        pass_to_pass_tests=pass_to_pass,
    )


# ---------------------------------------------------------------------------
# Task 2: Duration ParamType (click.Duration / click.DURATION)
# ---------------------------------------------------------------------------

def _task_002(base_repo_dir: Path, pass_to_pass: list[str]) -> TaskSpec:
    duration_impl = '''
class Duration(ParamType[t.Any]):
    """Parse human-readable duration strings into ``datetime.timedelta`` objects
    (or float seconds when ``as_seconds=True``).

    Supports units ``ms`` (milliseconds), ``s`` (seconds), ``m`` (minutes),
    ``h`` (hours), ``d`` (days), and ``w`` (weeks), including compound strings
    such as ``"1h30m15s"`` or ``"2d 4h"`` and fractional components such as
    ``"1.5h"``. Bare numeric values (e.g., ``"30"``) are treated as seconds when
    ``allow_bare_seconds=True``.
    """

    name = "duration"

    _UNIT_SECONDS: t.ClassVar[dict[str, float]] = {
        "ms": 0.001,
        "s": 1.0,
        "m": 60.0,
        "h": 3600.0,
        "d": 86400.0,
        "w": 604800.0,
    }

    def __init__(
        self,
        min_duration: t.Any = None,
        max_duration: t.Any = None,
        *,
        as_seconds: bool = False,
        allow_bare_seconds: bool = True,
    ) -> None:
        from datetime import timedelta

        self.as_seconds = as_seconds
        self.allow_bare_seconds = allow_bare_seconds
        self.min_duration: timedelta | None = self._coerce_bound(min_duration)
        self.max_duration: timedelta | None = self._coerce_bound(max_duration)

        if (
            self.min_duration is not None
            and self.max_duration is not None
            and self.min_duration > self.max_duration
        ):
            raise ValueError("'min_duration' cannot be greater than 'max_duration'.")

    @staticmethod
    def _coerce_bound(bound: t.Any) -> t.Any:
        from datetime import timedelta

        if bound is None:
            return None
        if isinstance(bound, timedelta):
            return bound
        if isinstance(bound, (int, float)) and not isinstance(bound, bool):
            return timedelta(seconds=float(bound))
        raise TypeError(f"Duration bound must be timedelta, int, float, or None; got {type(bound).__name__}.")

    def to_info_dict(self) -> dict[str, t.Any]:
        info_dict = super().to_info_dict()
        info_dict.update(
            min_duration=self.min_duration.total_seconds() if self.min_duration is not None else None,
            max_duration=self.max_duration.total_seconds() if self.max_duration is not None else None,
            as_seconds=self.as_seconds,
            allow_bare_seconds=self.allow_bare_seconds,
        )
        return info_dict

    def _parse_string(
        self, raw: str, param: Parameter | None, ctx: Context | None
    ) -> t.Any:
        import re
        from datetime import timedelta

        text = raw.strip()
        if not text:
            self.fail(_("Duration value cannot be empty."), param, ctx)

        if text.startswith("-"):
            self.fail(_("{value!r} cannot be a negative duration.").format(value=raw), param, ctx)

        if re.fullmatch(r"(?:\\d+(?:\\.\\d+)?|\\.\\d+)", text):
            if not self.allow_bare_seconds:
                self.fail(
                    _("{value!r} must include a duration unit (ms, s, m, h, d, w).").format(value=raw),
                    param,
                    ctx,
                )
            return timedelta(seconds=float(text))

        token_re = re.compile(r"(\\d+(?:\\.\\d+)?|\\.\\d+)\\s*(ms|s|m|h|d|w)", re.IGNORECASE)
        pos = 0
        seen_units: set[str] = set()
        total_seconds = 0.0

        for match in token_re.finditer(text):
            between = text[pos : match.start()]
            if between.strip():
                self.fail(_("{value!r} is not a valid duration.").format(value=raw), param, ctx)
            num_str, unit_raw = match.group(1), match.group(2).lower()
            if unit_raw in seen_units:
                self.fail(
                    _("Duplicate unit {unit!r} in duration {value!r}.").format(
                        unit=unit_raw, value=raw
                    ),
                    param,
                    ctx,
                )
            seen_units.add(unit_raw)
            total_seconds += float(num_str) * self._UNIT_SECONDS[unit_raw]
            pos = match.end()

        if pos == 0 or text[pos:].strip():
            self.fail(_("{value!r} is not a valid duration.").format(value=raw), param, ctx)

        return timedelta(seconds=total_seconds)

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> t.Any:
        from datetime import timedelta

        if isinstance(value, timedelta):
            td = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if value < 0:
                self.fail(_("{value!r} cannot be a negative duration.").format(value=value), param, ctx)
            if not self.allow_bare_seconds:
                self.fail(
                    _("{value!r} must include a duration unit (ms, s, m, h, d, w).").format(value=value),
                    param,
                    ctx,
                )
            td = timedelta(seconds=float(value))
        elif isinstance(value, str):
            td = self._parse_string(value, param, ctx)
        else:
            self.fail(_("{value!r} is not a valid duration.").format(value=value), param, ctx)

        if self.min_duration is not None and td < self.min_duration:
            self.fail(
                _("Duration {value} is smaller than minimum {min_val}.").format(
                    value=td, min_val=self.min_duration
                ),
                param,
                ctx,
            )
        if self.max_duration is not None and td > self.max_duration:
            self.fail(
                _("Duration {value} is larger than maximum {max_val}.").format(
                    value=td, max_val=self.max_duration
                ),
                param,
                ctx,
            )

        return td.total_seconds() if self.as_seconds else td

    def __repr__(self) -> str:
        return (
            f"Duration(min_duration={self.min_duration!r}, "
            f"max_duration={self.max_duration!r}, "
            f"as_seconds={self.as_seconds!r}, "
            f"allow_bare_seconds={self.allow_bare_seconds!r})"
        )
'''

    patch = _build_patch(
        base_repo_dir,
        {
            "src/click/types.py": [
                (
                    "#: A UUID parameter.\nUUID: t.Final[UUIDParameterType] = UUIDParameterType()",
                    duration_impl.lstrip("\n")
                    + "\n\n#: A UUID parameter.\nUUID: t.Final[UUIDParameterType] = UUIDParameterType()\n\n#: A duration parameter parsing human-readable durations into ``timedelta``.\nDURATION: t.Final[Duration] = Duration()",
                )
            ],
            "src/click/__init__.py": [
                (
                    "from .types import DateTime as DateTime\n",
                    "from .types import DateTime as DateTime\nfrom .types import DURATION as DURATION\nfrom .types import Duration as Duration\n",
                )
            ],
        },
    )

    instruction = """# Feature Request: `Duration` Parameter Type (`click.Duration` & `click.DURATION`)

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
"""

    test_code = '''from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_parses_single_and_compound_units():
    @click.command()
    @click.option("--timeout", type=click.DURATION)
    def cli(timeout):
        click.echo(f"{timeout.total_seconds()}")

    runner = CliRunner()
    for raw, expected_sec in [
        ("500ms", 0.5),
        ("30s", 30.0),
        ("2m", 120.0),
        ("1.5h", 5400.0),
        ("1h30m15s", 5415.0),
        ("1W 2D", 777600.0),
        ("45", 45.0),
    ]:
        res = runner.invoke(cli, ["--timeout", raw])
        assert res.exit_code == 0, res.output
        assert float(res.output.strip()) == pytest.approx(expected_sec)


def test_duration_as_seconds_and_disallow_bare_seconds():
    dt = click.Duration(as_seconds=True, allow_bare_seconds=False)
    assert dt.convert("2m30s", None, None) == pytest.approx(150.0)
    assert dt.convert(timedelta(minutes=1), None, None) == pytest.approx(60.0)

    with pytest.raises(click.BadParameter, match="unit"):
        dt.convert("30", None, None)
    with pytest.raises(click.BadParameter, match="unit"):
        dt.convert(30, None, None)


def test_duration_bounds_enforcement():
    dt = click.Duration(min_duration=timedelta(seconds=5), max_duration=60)
    assert dt.convert("5s", None, None) == timedelta(seconds=5)
    assert dt.convert("1m", None, None) == timedelta(seconds=60)

    with pytest.raises(click.BadParameter, match="smaller than minimum"):
        dt.convert("4s", None, None)
    with pytest.raises(click.BadParameter, match="larger than maximum"):
        dt.convert("61s", None, None)


def test_duration_rejects_invalid_and_duplicate_inputs():
    for bad in ["", "   ", "-5s", "10x", "1h2h", "1h bogus", "abc"]:
        with pytest.raises(click.BadParameter):
            click.DURATION.convert(bad, None, None)


def test_duration_invalid_constructor_bounds():
    with pytest.raises(ValueError, match="min_duration"):
        click.Duration(min_duration=10, max_duration=5)
    with pytest.raises(TypeError, match="Duration bound"):
        click.Duration(min_duration=True)


def test_duration_to_info_dict_and_none_passthrough():
    dt = click.Duration(min_duration=1, max_duration=timedelta(minutes=2), as_seconds=True)
    assert dt(None) is None
    assert dt.to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min_duration": 1.0,
        "max_duration": 120.0,
        "as_seconds": True,
        "allow_bare_seconds": True,
    }
'''

    f2p = [
        "tests/test_feature_duration_param_type.py::test_duration_parses_single_and_compound_units",
        "tests/test_feature_duration_param_type.py::test_duration_as_seconds_and_disallow_bare_seconds",
        "tests/test_feature_duration_param_type.py::test_duration_bounds_enforcement",
        "tests/test_feature_duration_param_type.py::test_duration_rejects_invalid_and_duplicate_inputs",
        "tests/test_feature_duration_param_type.py::test_duration_invalid_constructor_bounds",
        "tests/test_feature_duration_param_type.py::test_duration_to_info_dict_and_none_passthrough",
    ]

    return TaskSpec(
        task_id="click-002-duration-param-type",
        slug="duration-param-type",
        title="Lexical Duration ParamType with Bounds & Compound Units",
        variation_axis=VariationAxis.LEXICAL_PARAM_TYPE,
        difficulty="medium",
        target_subsystem="types.Duration & click.__init__",
        target_files=["src/click/types.py", "src/click/__init__.py"],
        new_public_symbols=["Duration", "DURATION"],
        description="Add click.Duration ParamType and click.DURATION singleton for human-readable durations.",
        instruction_md=instruction,
        feature_patch=patch,
        feature_test_filename="test_feature_duration_param_type.py",
        feature_test_code=test_code,
        fail_to_pass_tests=f2p,
        pass_to_pass_tests=pass_to_pass,
    )


# ---------------------------------------------------------------------------
# Task 3: Structured JSON Help Formatter & @click.help_json_option
# ---------------------------------------------------------------------------

def _task_003(base_repo_dir: Path, pass_to_pass: list[str]) -> TaskSpec:
    json_formatter_code = '''

class JSONHelpFormatter:
    """Structured JSON help formatter mirroring :class:`HelpFormatter` metadata
    into a deterministic machine-readable dictionary and JSON string.
    """

    def __init__(self, indent: int | None = 2) -> None:
        self.indent = indent
        self._data: dict[str, object] = {
            "name": None,
            "usage": "",
            "help": None,
            "epilog": None,
            "deprecated": False,
            "options": [],
            "arguments": [],
            "commands": [],
        }

    def set_metadata(
        self,
        *,
        name: str | None,
        usage: str,
        help_text: str | None,
        epilog: str | None,
        deprecated: bool | str,
    ) -> None:
        self._data["name"] = name
        self._data["usage"] = usage
        self._data["help"] = help_text
        self._data["epilog"] = epilog
        self._data["deprecated"] = deprecated

    def add_option(self, entry: dict[str, object]) -> None:
        options = self._data["options"]
        assert isinstance(options, list)
        options.append(entry)

    def add_argument(self, entry: dict[str, object]) -> None:
        arguments = self._data["arguments"]
        assert isinstance(arguments, list)
        arguments.append(entry)

    def add_command(self, entry: dict[str, object]) -> None:
        commands = self._data["commands"]
        assert isinstance(commands, list)
        commands.append(entry)

    def to_dict(self) -> dict[str, object]:
        return dict(self._data)

    def getvalue(self) -> str:
        import json

        return json.dumps(self._data, indent=self.indent)
'''

    patch = _build_patch(
        base_repo_dir,
        {
            "src/click/formatting.py": [
                (
                    "    def getvalue(self) -> str:\n        \"\"\"Returns the buffer contents.\"\"\"\n        return \"\".join(self.buffer)",
                    "    def getvalue(self) -> str:\n        \"\"\"Returns the buffer contents.\"\"\"\n        return \"\".join(self.buffer)\n"
                    + json_formatter_code,
                )
            ],
            "src/click/core.py": [
                (
                    "from .formatting import HelpFormatter",
                    "from .formatting import HelpFormatter\nfrom .formatting import JSONHelpFormatter",
                ),
                (
                    "    def get_help(self) -> str:\n        \"\"\"Helper method to get formatted help page for the current\n        context and command.\n        \"\"\"\n        return self.command.get_help(self)",
                    "    def get_help(self) -> str:\n        \"\"\"Helper method to get formatted help page for the current\n        context and command.\n        \"\"\"\n        return self.command.get_help(self)\n\n    def get_help_json(self, indent: int | None = 2) -> str:\n        \"\"\"Return structured JSON help for the current context and command.\"\"\"\n        return self.command.format_help_json(self, indent=indent)",
                ),
                (
                    "    def format_help(self, ctx: Context, formatter: HelpFormatter) -> None:",
                    "    def get_help_dict(self, ctx: Context) -> dict[str, t.Any]:\n        \"\"\"Build a structured, JSON-serializable help schema for this command.\"\"\"\n        formatter = JSONHelpFormatter()\n        usage_pieces = self.collect_usage_pieces(ctx)\n        usage = \" \".join(p for p in [ctx.command_path, *usage_pieces] if p)\n        help_text = (\n            inspect.cleandoc(self.help).partition(\"\\f\")[0]\n            if self.help is not None\n            else None\n        )\n        epilog = inspect.cleandoc(self.epilog) if self.epilog else None\n        formatter.set_metadata(\n            name=self.name,\n            usage=usage,\n            help_text=help_text,\n            epilog=epilog,\n            deprecated=self.deprecated,\n        )\n        for param in self.get_params(ctx):\n            if isinstance(param, Option):\n                if param.hidden:\n                    continue\n                formatter.add_option(\n                    {\n                        \"name\": param.name,\n                        \"opts\": list(param.opts),\n                        \"secondary_opts\": list(param.secondary_opts),\n                        \"type\": param.type.name,\n                        \"required\": param.required,\n                        \"is_flag\": param.is_flag,\n                        \"multiple\": param.multiple,\n                        \"default\": param._hide_unset(param._resolve_lazy_default(param.default)),\n                        \"help\": param.help,\n                        \"deprecated\": param.deprecated,\n                    }\n                )\n            elif isinstance(param, Argument):\n                formatter.add_argument(\n                    {\n                        \"name\": param.name,\n                        \"metavar\": param.make_metavar(ctx),\n                        \"type\": param.type.name,\n                        \"required\": param.required,\n                        \"nargs\": param.nargs,\n                        \"help\": param.help,\n                    }\n                )\n        return formatter.to_dict()\n\n    def format_help_json(self, ctx: Context, indent: int | None = 2) -> str:\n        \"\"\"Render structured command help as a JSON string.\"\"\"\n        import json\n\n        return json.dumps(self.get_help_dict(ctx), indent=indent)\n\n    def format_help(self, ctx: Context, formatter: HelpFormatter) -> None:",
                ),
                (
                    "    def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:\n        super().format_options(ctx, formatter)\n        self.format_commands(ctx, formatter)",
                    "    def get_help_dict(self, ctx: Context) -> dict[str, t.Any]:\n        data = super().get_help_dict(ctx)\n        commands: list[dict[str, t.Any]] = []\n        for subcommand in self.list_commands(ctx):\n            cmd = self.get_command(ctx, subcommand)\n            if cmd is None or cmd.hidden:\n                continue\n            commands.append(\n                {\n                    \"name\": subcommand,\n                    \"help\": cmd.get_short_help_str(),\n                    \"deprecated\": cmd.deprecated,\n                }\n            )\n        data[\"commands\"] = commands\n        return data\n\n    def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:\n        super().format_options(ctx, formatter)\n        self.format_commands(ctx, formatter)",
                ),
            ],
            "src/click/decorators.py": [
                (
                    "    kwargs.setdefault(\"callback\", show_help)\n\n    return option(*param_decls, **kwargs)",
                    "    kwargs.setdefault(\"callback\", show_help)\n\n    return option(*param_decls, **kwargs)\n\n\ndef help_json_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:\n    \"\"\"Pre-configured ``--help-json`` option that prints structured JSON help\n    to stdout and exits.\n    \"\"\"\n\n    def show_help_json(ctx: Context, param: Parameter, value: bool) -> None:\n        if value and not ctx.resilient_parsing:\n            echo(ctx.get_help_json())\n            ctx.exit()\n\n    if not param_decls:\n        param_decls = (\"--help-json\",)\n\n    kwargs.setdefault(\"is_flag\", True)\n    kwargs.setdefault(\"expose_value\", False)\n    kwargs.setdefault(\"is_eager\", True)\n    kwargs.setdefault(\"help\", _(\"Show help in JSON format and exit.\"))\n    kwargs.setdefault(\"callback\", show_help_json)\n\n    return option(*param_decls, **kwargs)",
                ),
            ],
            "src/click/__init__.py": [
                (
                    "from .decorators import help_option as help_option\n",
                    "from .decorators import help_json_option as help_json_option\nfrom .decorators import help_option as help_option\n",
                ),
                (
                    "from .formatting import HelpFormatter as HelpFormatter\n",
                    "from .formatting import HelpFormatter as HelpFormatter\nfrom .formatting import JSONHelpFormatter as JSONHelpFormatter\n",
                ),
            ],
        },
    )

    instruction = """# Feature Request: Structured JSON Help Formatter (`JSONHelpFormatter`, `format_help_json`, `@click.help_json_option`)

## Overview
Add machine-readable JSON help generation across Click commands and groups, enabling CLI tools and automation consumers to inspect usage, options, positional arguments, and subcommands in structured JSON.

## Requirements
1. **`JSONHelpFormatter` (`click.formatting` & `click.__init__`)**:
   - Add `JSONHelpFormatter(indent: int | None = 2)` in `click.formatting` and re-export it from `click`.
   - Provide `set_metadata(name, usage, help_text, epilog, deprecated)`, `add_option(entry)`, `add_argument(entry)`, `add_command(entry)`, `to_dict() -> dict[str, Any]`, and `getvalue() -> str`.
   - Schema keys: `"name"`, `"usage"`, `"help"`, `"epilog"`, `"deprecated"`, `"options"`, `"arguments"`, `"commands"`.

2. **Command & Context Introspection (`Command.get_help_dict`, `Command.format_help_json`, `Context.get_help_json`)**:
   - `Command.get_help_dict(self, ctx: Context) -> dict[str, Any]`:
     - Builds the structured help dictionary for the command using `JSONHelpFormatter`.
     - Extracts cleaned `help` (truncated at `\\f` like `format_help_text`) and `epilog`, `usage` combining `ctx.command_path` and `self.collect_usage_pieces(ctx)`.
     - Excludes hidden `Option` objects (`param.hidden is True`).
     - Populates each option with `name`, `opts`, `secondary_opts`, `type` (`param.type.name`), `required`, `is_flag`, `multiple`, `default` (resolved lazily with `UNSET` hidden as `None`), `help`, and `deprecated`.
     - Populates each `Argument` with `name`, `metavar`, `type`, `required`, `nargs`, and `help`.
   - `Group.get_help_dict(self, ctx: Context) -> dict[str, Any]`:
     - Extends `Command.get_help_dict(ctx)` by populating `"commands"` with visible subcommands (`not cmd.hidden`), each containing `"name"`, `"help"` (`cmd.get_short_help_str()`), and `"deprecated"`.
   - `Command.format_help_json(self, ctx: Context, indent: int | None = 2) -> str`: serializes `get_help_dict(ctx)` via `json.dumps(..., indent=indent)`.
   - `Context.get_help_json(self, indent: int | None = 2) -> str`: delegates to `self.command.format_help_json(self, indent=indent)`.

3. **Decorator `@click.help_json_option` (`click.decorators` & `click.__init__`)**:
   - Add `help_json_option(*param_decls: str, **kwargs: Any)` defaulting to `("--help-json",)`.
   - Configured as an eager, non-exposed boolean flag that prints `ctx.get_help_json()` to stdout and calls `ctx.exit()` when invoked (ignored during `ctx.resilient_parsing`).
"""

    test_code = '''import json
import click
from click.testing import CliRunner


def test_help_json_option_on_command():
    @click.command(epilog="See docs for details.")
    @click.help_json_option()
    @click.argument("target")
    @click.option("--count", "-c", type=int, default=3, help="Repeat count.")
    @click.option("--secret", hidden=True)
    def deploy(target, count, secret):
        """Deploy an artifact."""
        click.echo(target)

    runner = CliRunner()
    res = runner.invoke(deploy, ["--help-json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)

    assert payload["name"] == "deploy"
    assert payload["help"] == "Deploy an artifact."
    assert payload["epilog"] == "See docs for details."
    assert "TARGET" in payload["usage"]
    assert len(payload["arguments"]) == 1
    assert payload["arguments"][0]["name"] == "target"
    assert payload["arguments"][0]["required"] is True

    opt_names = [o["name"] for o in payload["options"]]
    assert "count" in opt_names
    assert "secret" not in opt_names
    count_opt = next(o for o in payload["options"] if o["name"] == "count")
    assert count_opt["default"] == 3
    assert count_opt["type"] == "integer"


def test_group_get_help_dict_lists_visible_subcommands():
    @click.group()
    @click.help_json_option("--schema")
    def cli():
        """Root CLI."""

    @cli.command()
    def build():
        """Build project."""

    @cli.command(hidden=True)
    def internal():
        """Hidden."""

    @cli.command(deprecated=True)
    def legacy():
        """Old cmd."""

    runner = CliRunner()
    res = runner.invoke(cli, ["--schema"])
    assert res.exit_code == 0
    payload = json.loads(res.output)
    cmd_names = [c["name"] for c in payload["commands"]]
    assert cmd_names == ["build", "legacy"]
    legacy_entry = next(c for c in payload["commands"] if c["name"] == "legacy")
    assert legacy_entry["deprecated"] is True


def test_json_help_formatter_direct_and_compact_indent():
    fmt = click.JSONHelpFormatter(indent=None)
    fmt.set_metadata(name="app", usage="app [OPTIONS]", help_text="Hi", epilog=None, deprecated=False)
    fmt.add_option({"name": "verbose"})
    raw = fmt.getvalue()
    assert "\\n" not in raw
    parsed = json.loads(raw)
    assert parsed["name"] == "app"
    assert parsed["options"] == [{"name": "verbose"}]


def test_command_format_help_json_truncates_form_feed():
    @click.command()
    def app():
        """First section.

        \\f
        Secret maintainer notes.
        """

    with click.Context(app, info_name="app") as ctx:
        data = json.loads(ctx.get_help_json())
    assert "First section." in data["help"]
    assert "Secret maintainer notes" not in data["help"]
'''

    f2p = [
        "tests/test_feature_json_help_formatter.py::test_help_json_option_on_command",
        "tests/test_feature_json_help_formatter.py::test_group_get_help_dict_lists_visible_subcommands",
        "tests/test_feature_json_help_formatter.py::test_json_help_formatter_direct_and_compact_indent",
        "tests/test_feature_json_help_formatter.py::test_command_format_help_json_truncates_form_feed",
    ]

    return TaskSpec(
        task_id="click-003-json-help-formatter",
        slug="json-help-formatter",
        title="Structured JSON Help Formatter & --help-json Option",
        variation_axis=VariationAxis.STRUCTURED_HELP_OUTPUT,
        difficulty="medium",
        target_subsystem="formatting.JSONHelpFormatter & decorators.help_json_option",
        target_files=["src/click/formatting.py", "src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
        new_public_symbols=["JSONHelpFormatter", "get_help_dict", "format_help_json", "get_help_json", "help_json_option"],
        description="Add JSONHelpFormatter, Command.format_help_json, and @click.help_json_option.",
        instruction_md=instruction,
        feature_patch=patch,
        feature_test_filename="test_feature_json_help_formatter.py",
        feature_test_code=test_code,
        fail_to_pass_tests=f2p,
        pass_to_pass_tests=pass_to_pass,
    )


# ---------------------------------------------------------------------------
# Task 4: Group Command Aliases (Group.add_command(..., aliases=...))
# ---------------------------------------------------------------------------

def _task_004(base_repo_dir: Path, pass_to_pass: list[str]) -> TaskSpec:
    patch = _build_patch(
        base_repo_dir,
        {
            "src/click/core.py": [
                (
                    "        self.invoked_subcommand = None",
                    "        self.invoked_subcommand = None\n        self.invoked_alias: str | None = None",
                ),
                (
                    "        #: The registered subcommands by their exported names.\n        self.commands = commands",
                    "        #: The registered subcommands by their exported names.\n        self.commands = commands\n        self._aliases: dict[str, str] = {}\n        self._command_aliases: dict[str, list[str]] = {}",
                ),
                (
                    "    def add_command(self, cmd: Command, name: str | None = None) -> None:\n        \"\"\"Registers another :class:`Command` with this group.  If the name\n        is not provided, the name of the command is used.\n        \"\"\"\n        name = name or cmd.name\n        if name is None:\n            raise TypeError(\"Command has no name.\")\n        _check_nested_chain(self, name, cmd, register=True)\n        self.commands[name] = cmd",
                    "    def add_command(\n        self,\n        cmd: Command,\n        name: str | None = None,\n        aliases: cabc.Sequence[str] | None = None,\n    ) -> None:\n        \"\"\"Registers another :class:`Command` with this group.  If the name\n        is not provided, the name of the command is used.\n        \"\"\"\n        name = name or cmd.name\n        if name is None:\n            raise TypeError(\"Command has no name.\")\n        if name in self._aliases:\n            raise ValueError(\n                f\"Command name {name!r} collides with existing alias for {self._aliases[name]!r}.\"\n            )\n        normalized_aliases: list[str] = []\n        for alias in aliases or ():\n            if not alias or not alias.strip():\n                raise ValueError(\"Command alias cannot be empty.\")\n            if alias == name or alias in self.commands:\n                raise ValueError(f\"Alias {alias!r} collides with existing command.\")\n            if alias in self._aliases and self._aliases[alias] != name:\n                raise ValueError(\n                    f\"Alias {alias!r} is already registered for command {self._aliases[alias]!r}.\"\n                )\n            if alias not in normalized_aliases:\n                normalized_aliases.append(alias)\n        _check_nested_chain(self, name, cmd, register=True)\n        self.commands[name] = cmd\n        if normalized_aliases:\n            self._command_aliases[name] = normalized_aliases\n            for alias in normalized_aliases:\n                self._aliases[alias] = name\n\n    def list_aliases(self, ctx: Context) -> dict[str, str]:\n        \"\"\"Return a mapping of registered alias names to canonical command names.\"\"\"\n        return dict(self._aliases)",
                ),
                (
                    "        def decorator(f: t.Callable[..., t.Any]) -> Command:\n            cmd: Command = command(*args, **kwargs)(f)\n            self.add_command(cmd)\n            return cmd",
                    "        aliases = kwargs.pop(\"aliases\", None)\n\n        def decorator(f: t.Callable[..., t.Any]) -> Command:\n            cmd: Command = command(*args, **kwargs)(f)\n            self.add_command(cmd, aliases=aliases)\n            return cmd",
                ),
                (
                    "        def decorator(f: t.Callable[..., t.Any]) -> Group:\n            cmd: Group = group(*args, **kwargs)(f)\n            self.add_command(cmd)\n            return cmd",
                    "        aliases = kwargs.pop(\"aliases\", None)\n\n        def decorator(f: t.Callable[..., t.Any]) -> Group:\n            cmd: Group = group(*args, **kwargs)(f)\n            self.add_command(cmd, aliases=aliases)\n            return cmd",
                ),
                (
                    "            commands.append((subcommand, cmd))\n\n        # allow for 3 times the default spacing\n        if len(commands):\n            limit = formatter.width - 6 - max(len(cmd[0]) for cmd in commands)\n\n            rows = []\n            for subcommand, cmd in commands:\n                help = cmd.get_short_help_str(limit)\n                rows.append((subcommand, help))",
                    "            aliases = self._command_aliases.get(subcommand, [])\n            label = f\"{subcommand} ({', '.join(aliases)})\" if aliases else subcommand\n            commands.append((label, cmd))\n\n        # allow for 3 times the default spacing\n        if len(commands):\n            limit = formatter.width - 6 - max(len(cmd[0]) for cmd in commands)\n\n            rows = []\n            for label, cmd in commands:\n                help = cmd.get_short_help_str(limit)\n                rows.append((label, help))",
                ),
                (
                    "                cmd_name, cmd, args = self.resolve_command(ctx, args)\n                assert cmd is not None\n                ctx.invoked_subcommand = cmd_name\n                super().invoke(ctx)\n                sub_ctx = cmd.make_context(cmd_name, args, parent=ctx)",
                    "                raw_cmd_name = args[0] if args else None\n                cmd_name, cmd, args = self.resolve_command(ctx, args)\n                assert cmd is not None\n                ctx.invoked_subcommand = cmd_name\n                ctx.invoked_alias = (\n                    raw_cmd_name if raw_cmd_name and raw_cmd_name != cmd_name else None\n                )\n                super().invoke(ctx)\n                sub_ctx = cmd.make_context(cmd_name, args, parent=ctx)",
                ),
                (
                    "        # Get the command\n        cmd = self.get_command(ctx, cmd_name)\n\n        # If we can't find the command but there is a normalization\n        # function available, we try with that one.\n        if cmd is None and ctx.token_normalize_func is not None:\n            cmd_name = ctx.token_normalize_func(cmd_name)\n            cmd = self.get_command(ctx, cmd_name)\n\n        # If we don't find the command we want to show an error message\n        # to the user that it was not provided.  However, there is\n        # something else we should do: if the first argument looks like\n        # an option we want to kick off parsing again for arguments to\n        # resolve things like --help which now should go to the main\n        # place.\n        if cmd is None and not ctx.resilient_parsing:\n            if _split_opt(cmd_name)[0]:\n                self.parse_args(ctx, args)\n            raise NoSuchCommand(cmd_name, possibilities=self.commands, ctx=ctx)",
                    "        # Get the command (directly or via registered alias)\n        cmd = self.get_command(ctx, cmd_name)\n        if cmd is None and cmd_name in self._aliases:\n            cmd_name = self._aliases[cmd_name]\n            cmd = self.get_command(ctx, cmd_name)\n\n        # If we can't find the command but there is a normalization\n        # function available, we try with that one.\n        if cmd is None and ctx.token_normalize_func is not None:\n            normalized = ctx.token_normalize_func(cmd_name)\n            cmd_name = self._aliases.get(normalized, normalized)\n            cmd = self.get_command(ctx, cmd_name)\n\n        # If we don't find the command we want to show an error message\n        # to the user that it was not provided.  However, there is\n        # something else we should do: if the first argument looks like\n        # an option we want to kick off parsing again for arguments to\n        # resolve things like --help which now should go to the main\n        # place.\n        if cmd is None and not ctx.resilient_parsing:\n            if _split_opt(cmd_name)[0]:\n                self.parse_args(ctx, args)\n            possibilities = [*self.commands, *self._aliases]\n            raise NoSuchCommand(cmd_name, possibilities=possibilities, ctx=ctx)",
                ),
            ]
        },
    )

    instruction = """# Feature Request: First-Class Subcommand Aliases on `click.Group`

## Overview
Add native support for subcommand aliases on `click.Group` across command registration, decorator syntax, command dispatch/normalization, help formatting, and typo suggestions.

## Requirements
1. **Registration API (`Group.add_command`, `@group.command`, `@group.group`)**:
   - Extend `Group.add_command(self, cmd: Command, name: str | None = None, aliases: Sequence[str] | None = None) -> None`.
   - Extend `Group.command(..., aliases=...)` and `Group.group(..., aliases=...)` decorators to forward `aliases` to `add_command`.
   - Add `Group.list_aliases(self, ctx: Context) -> dict[str, str]` returning `{alias: canonical_name}`.
   - Raise `ValueError` on invalid or conflicting aliases:
     - empty/whitespace-only alias,
     - alias equal to the command's own canonical name or any registered command name,
     - alias already registered for a different command, or registering a command whose name collides with an existing alias.

2. **Command Resolution & Context Tracking**:
   - In `Group.resolve_command(ctx, args)`, if `cmd_name` is not a direct command name, check registered aliases (and also check `self._aliases` after applying `ctx.token_normalize_func` if set).
   - Return the **canonical** command name (`cmd_name`) and `Command` object.
   - In `Group.invoke(ctx)`, keep `ctx.invoked_subcommand` set to the canonical command name, and set `ctx.invoked_alias` to the raw alias string when invoked via an alias (or `None` when invoked directly by canonical name). Initialize `ctx.invoked_alias = None` in `Context.__init__`.
   - Include registered aliases in `NoSuchCommand(..., possibilities=...)` so typo suggestions work for aliases too.

3. **Help Formatting (`Group.format_commands`)**:
   - When a visible command has registered aliases, display it as `<name> (<alias1>, <alias2>)` in the `Commands:` section of `--help`.
   - Commands without aliases must render identically to upstream (`<name>`).
"""

    test_code = '''import pytest
import click
from click.testing import CliRunner


def test_group_command_alias_dispatch_and_context_tracking():
    seen = []

    @click.group()
    @click.pass_context
    def cli(ctx):
        seen.append((ctx.invoked_subcommand, ctx.invoked_alias))

    @cli.command(aliases=["d", "dep"])
    @click.argument("env")
    def deploy(env):
        """Deploy to environment."""
        click.echo(f"deploying:{env}")

    runner = CliRunner()
    res1 = runner.invoke(cli, ["d", "prod"])
    assert res1.exit_code == 0
    assert res1.output.strip() == "deploying:prod"
    assert seen[-1] == ("deploy", "d")

    res2 = runner.invoke(cli, ["deploy", "stage"])
    assert res2.exit_code == 0
    assert seen[-1] == ("deploy", None)


def test_group_nested_subgroup_alias_and_list_aliases():
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["db"])
    def database():
        """Database commands."""

    @database.command(aliases=["m"])
    def migrate():
        click.echo("migrated")

    with click.Context(cli) as ctx:
        assert cli.list_aliases(ctx) == {"db": "database"}

    runner = CliRunner()
    res = runner.invoke(cli, ["db", "m"])
    assert res.exit_code == 0
    assert res.output.strip() == "migrated"


def test_alias_collision_and_empty_validation():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls"])
    def list_items():
        pass

    with pytest.raises(ValueError, match="already registered"):
        cli.add_command(click.Command("other"), aliases=["ls"])

    with pytest.raises(ValueError, match="collides with existing alias"):
        cli.add_command(click.Command("ls"))

    with pytest.raises(ValueError, match="collides with existing command"):
        cli.add_command(click.Command("dup"), aliases=["list-items"])

    with pytest.raises(ValueError, match="cannot be empty"):
        cli.add_command(click.Command("empty_alias"), aliases=["  "])


def test_alias_help_formatting_and_fuzzy_suggestion():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["co", "check"])
    def checkout():
        """Switch branches."""

    @cli.command()
    def status():
        """Show status."""

    runner = CliRunner()
    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "checkout (co, check)" in help_res.output
    assert "status" in help_res.output

    typo_res = runner.invoke(cli, ["chekc"])
    assert typo_res.exit_code == 2
    assert "check" in typo_res.output


def test_alias_with_token_normalize_func():
    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["rm"])
    def remove():
        click.echo("removed")

    runner = CliRunner()
    res = runner.invoke(cli, ["RM"])
    assert res.exit_code == 0
    assert res.output.strip() == "removed"
'''

    f2p = [
        "tests/test_feature_group_command_aliases.py::test_group_command_alias_dispatch_and_context_tracking",
        "tests/test_feature_group_command_aliases.py::test_group_nested_subgroup_alias_and_list_aliases",
        "tests/test_feature_group_command_aliases.py::test_alias_collision_and_empty_validation",
        "tests/test_feature_group_command_aliases.py::test_alias_help_formatting_and_fuzzy_suggestion",
        "tests/test_feature_group_command_aliases.py::test_alias_with_token_normalize_func",
    ]

    return TaskSpec(
        task_id="click-004-group-command-aliases",
        slug="group-command-aliases",
        title="First-Class Subcommand Aliases on Group",
        variation_axis=VariationAxis.COMMAND_ROUTING_ALIASES,
        difficulty="medium",
        target_subsystem="core.Group & Context",
        target_files=["src/click/core.py"],
        new_public_symbols=["list_aliases", "invoked_alias"],
        description="Add subcommand alias registration, resolution, help display, and collision checks on click.Group.",
        instruction_md=instruction,
        feature_patch=patch,
        feature_test_filename="test_feature_group_command_aliases.py",
        feature_test_code=test_code,
        fail_to_pass_tests=f2p,
        pass_to_pass_tests=pass_to_pass,
    )


# ---------------------------------------------------------------------------
# Task 5: Layered .env Dotfile Resolution (Context(..., env_file=...) & parse_env_file)
# ---------------------------------------------------------------------------

def _task_005(base_repo_dir: Path, pass_to_pass: list[str]) -> TaskSpec:
    parse_env_fn = '''

def parse_env_file(path: str | os.PathLike[str]) -> dict[str, str]:
    """Parse a ``.env`` file into a dictionary without mutating ``os.environ``.

    Supports blank lines, ``#`` comments, optional ``export `` prefixes,
    unquoted values (with inline `` #`` comment stripping), single-quoted
    literals, and double-quoted strings with standard escapes (``\\n``, ``\\t``,
    ``\\\"``, ``\\\\``).
    """
    file_path = os.fspath(path)
    with open(file_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()

    result: dict[str, str] = {}
    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export ") :].lstrip()
        if "=" not in stripped:
            raise ValueError(f"Invalid env line {line_no} in {file_path!r}: missing '='")

        key, raw_val = stripped.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Invalid env line {line_no} in {file_path!r}: empty key")

        val = raw_val.lstrip()
        if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
            inner = val[1:-1]
            inner = (
                inner.replace("\\\\n", "\\n")
                .replace("\\\\t", "\\t")
                .replace('\\\\"', '"')
                .replace("\\\\\\\\", "\\\\")
            )
            parsed = inner
        elif len(val) >= 2 and val[0] == "'" and val[-1] == "'":
            parsed = val[1:-1]
        else:
            comment_idx = val.find(" #")
            if comment_idx != -1:
                val = val[:comment_idx]
            parsed = val.strip()

        result[key] = parsed

    return result
'''

    patch = _build_patch(
        base_repo_dir,
        {
            "src/click/utils.py": [
                (
                    "def _detect_program_name(",
                    parse_env_fn.lstrip("\n") + "\n\ndef _detect_program_name(",
                )
            ],
            "src/click/__init__.py": [
                (
                    "from .utils import open_file as open_file\n",
                    "from .utils import open_file as open_file\nfrom .utils import parse_env_file as parse_env_file\n",
                )
            ],
            "src/click/core.py": [
                (
                    "        color: bool | None = None,\n        show_default: bool | None = None,\n    ) -> None:",
                    "        color: bool | None = None,\n        show_default: bool | None = None,\n        env_file: str | os.PathLike[str] | cabc.Sequence[str | os.PathLike[str]] | None = None,\n    ) -> None:",
                ),
                (
                    "        self.auto_envvar_prefix = auto_envvar_prefix\n",
                    "        self.auto_envvar_prefix = auto_envvar_prefix\n\n        env_map: dict[str, str] = {}\n        if parent is not None:\n            env_map.update(parent.env_map)\n        if env_file is not None:\n            from .utils import parse_env_file\n\n            if isinstance(env_file, (str, os.PathLike)):\n                env_files: cabc.Sequence[str | os.PathLike[str]] = (env_file,)\n            else:\n                env_files = env_file\n            for ef in env_files:\n                env_map.update(parse_env_file(ef))\n        self.env_map: dict[str, str] = env_map\n",
                ),
                (
                    "        if isinstance(self.envvar, str):\n            rv = os.environ.get(self.envvar)\n\n            if rv:\n                return rv\n        else:\n            for envvar in self.envvar:\n                rv = os.environ.get(envvar)\n\n                # Return the first non-empty value of the list of environment variables.\n                if rv:\n                    return rv\n                # Else, absence of value is interpreted as an environment variable that\n                # is not set, so proceed to the next one.\n\n        return None",
                    "        envvars = (self.envvar,) if isinstance(self.envvar, str) else self.envvar\n        for envvar in envvars:\n            rv = os.environ.get(envvar)\n            if rv:\n                return rv\n            rv = ctx.env_map.get(envvar)\n            if rv:\n                return rv\n\n        return None",
                ),
                (
                    "        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:\n            envvar = f\"{ctx.auto_envvar_prefix}_{self.name.upper()}\"\n            rv = os.environ.get(envvar)\n\n            if rv:\n                return rv",
                    "        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:\n            envvar = f\"{ctx.auto_envvar_prefix}_{self.name.upper()}\"\n            rv = os.environ.get(envvar) or ctx.env_map.get(envvar)\n\n            if rv:\n                return rv",
                ),
            ],
        },
    )

    instruction = """# Feature Request: Layered `.env` File Resolution (`parse_env_file` & `Context.env_file`)

## Overview
Add non-mutating `.env` file parsing and layered environment variable resolution to `click.Context` and `click.Parameter`, allowing CLIs to read configuration from one or more `.env` files while keeping `os.environ` strictly isolated and higher-priority.

## Requirements
1. **`parse_env_file(path: str | os.PathLike[str]) -> dict[str, str]` (`click.utils` & `click.__init__`)**:
   - Reads the specified file as UTF-8 and returns a `dict[str, str]` without modifying `os.environ`.
   - Raises `FileNotFoundError` if the file does not exist.
   - Ignores blank lines and comment lines starting with `#`.
   - Supports optional leading `export ` keyword before `KEY=VALUE`.
   - Strips inline comments (` #...`) on unquoted values, trims surrounding whitespace on unquoted keys/values.
   - Supports single-quoted (`'...'`, literal) and double-quoted (`"..."`, unescaping `\\n`, `\\t`, `\\"`, `\\\\`) values.
   - Raises `ValueError` on malformed non-comment lines missing `=` or having an empty key.

2. **`Context(..., env_file=...)` & `ctx.env_map` (`click.core`)**:
   - Extend `Context.__init__` to accept `env_file: str | os.PathLike[str] | Sequence[str | os.PathLike[str]] | None = None`.
   - Maintain `self.env_map: dict[str, str]` on `Context`:
     - Inherit entries from `parent.env_map` when `parent` is present.
     - If `env_file` is provided (a single path or a sequence of paths), parse each file in order using `parse_env_file` and merge into `self.env_map` (later files override earlier files and parent entries).
   - Works seamlessly when passed via `context_settings={"env_file": ...}` on `Command` or `Group`.

3. **Precedence in `Parameter.resolve_envvar_value(ctx)`**:
   - When resolving `self.envvar` (including `auto_envvar_prefix`-derived envvars), check `os.environ` first for each variable name; if missing or empty, fall back to `ctx.env_map`.
   - Thus precedence order is: CLI arguments > `os.environ` > `ctx.env_map` (`.env` files) > `default_map` > parameter `default`.
   - Values resolved from `ctx.env_map` must report `ParameterSource.ENVIRONMENT` via `ctx.get_parameter_source(...)` and must **never** mutate `os.environ`.
"""

    test_code = '''import os
import pytest
import click
from click.testing import CliRunner


def test_parse_env_file_formats_and_errors(tmp_path):
    env_p = tmp_path / ".env"
    env_p.write_text(
        "# Comment line\\n"
        "\\n"
        "PLAIN=hello world # inline comment\\n"
        "export QUOTED_DOUBLE=\\"line1\\\\nline2\\\\t\\\\\\"ok\\\\\\"\\"\\n"
        "QUOTED_SINGLE='literal # not comment'\\n",
        encoding="utf-8",
    )
    parsed = click.parse_env_file(env_p)
    assert parsed == {
        "PLAIN": "hello world",
        "QUOTED_DOUBLE": 'line1\\nline2\\t"ok"',
        "QUOTED_SINGLE": "literal # not comment",
    }

    bad_p = tmp_path / "bad.env"
    bad_p.write_text("NO_EQUALS_HERE\\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing '='"):
        click.parse_env_file(bad_p)

    with pytest.raises(FileNotFoundError):
        click.parse_env_file(tmp_path / "missing.env")


def test_context_env_file_precedence_and_non_mutation(tmp_path):
    base_env = tmp_path / ".env.base"
    base_env.write_text("APP_HOST=base.local\\nAPP_PORT=8000\\n", encoding="utf-8")
    local_env = tmp_path / ".env.local"
    local_env.write_text("APP_PORT=9000\\n", encoding="utf-8")

    @click.command()
    @click.option("--host", envvar="APP_HOST", default="default.local")
    @click.option("--port", envvar="APP_PORT", type=int, default=80)
    @click.pass_context
    def cli(ctx, host, port):
        src_host = ctx.get_parameter_source("host").name
        src_port = ctx.get_parameter_source("port").name
        click.echo(f"{host}:{port}:{src_host}:{src_port}")

    runner = CliRunner()
    # 1. Multi-file layering without os.environ mutation
    res = runner.invoke(cli, [], env_file=[base_env, local_env])
    assert res.exit_code == 0, res.output
    assert res.output.strip() == "base.local:9000:ENVIRONMENT:ENVIRONMENT"
    assert "APP_HOST" not in os.environ
    assert "APP_PORT" not in os.environ

    # 2. os.environ beats env_file, CLI beats os.environ
    res2 = runner.invoke(
        cli,
        ["--port", "7777"],
        env={"APP_HOST": "real.env.local"},
        env_file=[base_env, local_env],
    )
    assert res2.exit_code == 0
    assert res2.output.strip() == "real.env.local:7777:ENVIRONMENT:COMMANDLINE"


def test_env_file_beats_default_map_and_inherits_to_subcommands(tmp_path):
    env_p = tmp_path / ".env"
    env_p.write_text("MYCLI_SUB_RETRIES=5\\n", encoding="utf-8")

    @click.group(context_settings={"auto_envvar_prefix": "MYCLI", "env_file": env_p})
    def mycli():
        pass

    @mycli.command()
    @click.option("--retries", type=int, default=1)
    def sub(retries):
        click.echo(f"retries={retries}")

    runner = CliRunner()
    res = runner.invoke(mycli, ["sub"], default_map={"sub": {"retries": 2}})
    assert res.exit_code == 0, res.output
    assert res.output.strip() == "retries=5"
'''

    f2p = [
        "tests/test_feature_env_prefix_dotfile_loader.py::test_parse_env_file_formats_and_errors",
        "tests/test_feature_env_prefix_dotfile_loader.py::test_context_env_file_precedence_and_non_mutation",
        "tests/test_feature_env_prefix_dotfile_loader.py::test_env_file_beats_default_map_and_inherits_to_subcommands",
    ]

    return TaskSpec(
        task_id="click-005-env-prefix-dotfile-loader",
        slug="env-prefix-dotfile-loader",
        title="Layered .env Dotfile Resolution & Context Inheritance",
        variation_axis=VariationAxis.CONTEXT_ENV_RESOLUTION,
        difficulty="medium",
        target_subsystem="utils.parse_env_file & Context.env_map",
        target_files=["src/click/utils.py", "src/click/core.py", "src/click/__init__.py"],
        new_public_symbols=["parse_env_file", "env_file", "env_map"],
        description="Add non-mutating .env file parsing and layered env_file precedence to Context and Parameter.",
        instruction_md=instruction,
        feature_patch=patch,
        feature_test_filename="test_feature_env_prefix_dotfile_loader.py",
        feature_test_code=test_code,
        fail_to_pass_tests=f2p,
        pass_to_pass_tests=pass_to_pass,
    )


def build_click_blueprints(
    base_repo_dir: Path,
    pass_to_pass_tests: list[str],
) -> list[TaskSpec]:
    """Build all 5 orthogonal feature-development blueprints for pallets/click @ 8.5.1."""
    return [
        _task_001(base_repo_dir, pass_to_pass_tests),
        _task_002(base_repo_dir, pass_to_pass_tests),
        _task_003(base_repo_dir, pass_to_pass_tests),
        _task_004(base_repo_dir, pass_to_pass_tests),
        _task_005(base_repo_dir, pass_to_pass_tests),
    ]
