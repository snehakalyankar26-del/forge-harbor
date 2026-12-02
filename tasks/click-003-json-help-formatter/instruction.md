# Feature Request: Structured JSON Help Formatter (`JSONHelpFormatter`, `format_help_json`, `@click.help_json_option`)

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
     - Extracts cleaned `help` (truncated at `\f` like `format_help_text`) and `epilog`, `usage` combining `ctx.command_path` and `self.collect_usage_pieces(ctx)`.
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
