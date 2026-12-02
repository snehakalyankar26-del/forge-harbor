# Feature Request: Declarative Parameter Constraints (`mutually_exclusive` & `requires`)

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
