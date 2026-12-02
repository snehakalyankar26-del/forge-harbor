# Feature Request: Layered `.env` File Resolution (`parse_env_file` & `Context.env_file`)

## Overview
Add non-mutating `.env` file parsing and layered environment variable resolution to `click.Context` and `click.Parameter`, allowing CLIs to read configuration from one or more `.env` files while keeping `os.environ` strictly isolated and higher-priority.

## Requirements
1. **`parse_env_file(path: str | os.PathLike[str]) -> dict[str, str]` (`click.utils` & `click.__init__`)**:
   - Reads the specified file as UTF-8 and returns a `dict[str, str]` without modifying `os.environ`.
   - Raises `FileNotFoundError` if the file does not exist.
   - Ignores blank lines and comment lines starting with `#`.
   - Supports optional leading `export ` keyword before `KEY=VALUE`.
   - Strips inline comments (` #...`) on unquoted values, trims surrounding whitespace on unquoted keys/values.
   - Supports single-quoted (`'...'`, literal) and double-quoted (`"..."`, unescaping `\n`, `\t`, `\"`, `\\`) values.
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
