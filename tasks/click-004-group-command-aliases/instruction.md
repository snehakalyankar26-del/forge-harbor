# Feature Request: First-Class Subcommand Aliases on `click.Group`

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
