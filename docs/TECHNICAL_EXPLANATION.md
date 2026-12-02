# ForgeHarbor Technical Explanation

## 1. Problem Framing & Design Philosophy

Generating coding agent benchmarks that are simultaneously **realistic**, **non-trivial**, **leak-free**, and **reproducibly gradable inside Harbor v0.25.x** requires treating benchmark creation as a deterministic software engineering compiler rather than an ad-hoc prompt wrapper.

**ForgeHarbor** models task generation as a multi-stage verified pipeline:
1. **Grounded Repository Cartography**: Instead of feeding raw files blindly to an LLM, ForgeHarbor parses the target repository (`pallets/click` at pinned release `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) into an AST symbol graph and runs the full baseline test suite to obtain verified `pass_to_pass` invariants.
2. **Orthogonal 5-Axis Variation**: Every generated task is constrained to a distinct architectural subsystem and behavioral axis so the 5 tasks test genuinely different capabilities of a coding agent rather than cosmetic rewordings.
3. **Dual-Mode Synthesis with Sandboxed Self-Repair**:
   - **Live LLM Mode** (`--mode llm` or `--mode auto` with `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`): Generates candidate feature specs, unified diffs, and pytest suites, then runs an automated sandbox verification loop (`nop` must fail, `git apply` must succeed, `oracle` must pass) feeding compiler/test errors back into up to `max_repairs=3` repair rounds.
   - **Deterministic Blueprint Mode** (`--mode blueprint` or `--mode auto` offline): Produces 5 deeply engineered, AST-verified feature tasks directly from the checked-out commit via `difflib` against the live AST, guaranteeing 100% deterministic execution in offline judging environments and CI.
4. **Hardened Harbor v0.25.x Grading**: Every task embeds `tests/grade.py` implementing the exact Hackathon reward contract:
   - Any failure in `pass_to_pass` regression tests forces `reward = 0.0`.
   - Zero regression failures and all `fail_to_pass` feature tests passing yields `reward = 1.0`.
   - Partial feature passes yield `passed_f2p / total_f2p`.

## 2. Target Repository & Commit Selection

- **Repository**: `https://github.com/pallets/click`
- **Release Tag**: `8.5.1`
- **Base Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Why `pallets/click` @ `8.5.1`?**
  - Zero runtime third-party dependencies (`flit_core` build backend + `pytest`), enabling fast, hermetically reproducible Docker builds (`python:3.12.8-slim-bookworm`).
  - Rich, mature, well-tested CLI architecture (`core.py`, `types.py`, `formatting.py`, `decorators.py`, `utils.py`, `exceptions.py`) with 2,350+ passing baseline tests and strict `filterwarnings = ["error"]` policy.
  - Clean separation between public APIs and internals, ideal for testing realistic feature development.

## 3. Task Variation Strategy (5 Orthogonal Axes)

| Task ID | Variation Axis | Target Subsystem | Core Engineering Challenge |
| :--- | :--- | :--- | :--- |
| `click-001-option-conflict-groups` | `cross_parameter_constraints` | `core.Parameter` & `Command.parse_args` | Declarative `mutually_exclusive` / `requires` graph checked strictly against `ParameterSource` (`COMMANDLINE`, `ENVIRONMENT`, `PROMPT` vs `DEFAULT`). |
| `click-002-duration-param-type` | `lexical_parameter_type` | `types.Duration` & `click.__init__` | Compound lexical duration parser (`ms`, `s`, `m`, `h`, `d`, `w`), duplicate-unit rejection, `min_duration`/`max_duration` bounds, and `as_seconds` conversion. |
| `click-003-json-help-formatter` | `structured_help_output` | `formatting.JSONHelpFormatter` & `decorators.help_json_option` | Machine-readable JSON schema generation across `Command` and `Group`, hidden parameter/command filtering, form-feed truncation, and eager `--help-json` flag. |
| `click-004-group-command-aliases` | `command_routing_aliases` | `core.Group` & `Context` | Alias registration, collision checking (`ValueError`), `token_normalize_func` integration, `ctx.invoked_alias` tracking, help formatting, and fuzzy `NoSuchCommand` hints. |
| `click-005-env-prefix-dotfile-loader` | `context_env_resolution` | `utils.parse_env_file`, `Context.env_map`, `Parameter` | Non-mutating `.env` parser, multi-file layering, subcommand context inheritance, and precedence chain (`CLI > os.environ > env_file > default_map > default`). |

## 4. Reused Components & Model Declarations

- **Reused Components**:
  - `harbor==0.25.0` (`TaskConfig`, `lint_task`, `OracleAgent`, `NopAgent`, `Verifier`).
  - `pallets/click` `CliRunner`, `ParameterSource`, `ParamType`, `HelpFormatter`, and `pytest` suite.
  - Python standard library `ast`, `difflib`, `tomllib`, `xml.etree.ElementTree`, and `pydantic`.
- **LLM & Tooling Declarations**:
  - Optional LLM synthesis supports Google Gemini (`gemini-2.5-flash` via `GEMINI_API_KEY`), OpenAI (`gpt-4.1` via `OPENAI_API_KEY`), and Anthropic (`claude-sonnet-4-20250514` via `ANTHROPIC_API_KEY`).
  - All task specifications, reference patches, tests, and validation scripts in this repository are self-contained and verified offline in deterministic mode.

## 5. Key Assumptions & Edge-Case Mitigations

1. **`Parameter.to_info_dict()` Backward Compatibility**: Upstream `tests/test_info_dict.py` asserts exact dictionary equality on `Option.to_info_dict()` and `Command.to_info_dict()`. Adding unconditional keys breaks regression tests; therefore Task 1 appends `"mutually_exclusive"` / `"requires"` only when non-empty.
2. **Harbor `reward.json` vs `reward.txt`**: Harbor 0.25.0 `Verifier._parse_reward_json()` requires every JSON value in `reward.json` to be numeric (`int | float`). Writing structured diagnostic breakdowns to `/logs/verifier/details.json` and the scalar float to `/logs/verifier/reward.txt` prevents `VerifierOutputParseError`.
3. **Working-Directory Sensitivity in `click` Tests**: Upstream `tests/test_utils/test__expand_args.py::test_expand_args` globs `*.toml` in `cwd`, requiring `cd /app` inside `tests/test.sh` before invoking `pytest`.
4. **Harbor Lint Strictness**: `environment/Dockerfile` pins `flit-core==3.12.0` and `pytest==8.4.1`, `tests/test.sh` performs zero runtime `pip install` or network calls, and `task.toml` uses valid `schema_version = "1.4"` with `[metadata.harbor.lint] ignore = ["shared-verifier"]` (since feature tasks grade agent edits made inside `/app`).

## 6. Observed Validation Failure Cases & Documented Fixes

During automated verification of the 5-task suite against the full 2,350-test `pallets/click` baseline, our validation harness surfaced three concrete failure modes that were diagnosed and resolved in the pipeline:

1. **Auto-Envvar Override Shadowing in `Option.resolve_envvar_value` (`click-005`)**:
   - *Failure*: `test_env_file_beats_default_map_and_inherits_to_subcommands` returned `retries=2` (from `default_map`) instead of `retries=5` (from `.env` via `auto_envvar_prefix="MYCLI"`), yielding `oracle` reward `0.666667`.
   - *Root Cause*: `Option.resolve_envvar_value` in `src/click/core.py` resolves explicit `self.envvar` via `super().resolve_envvar_value(ctx)`, then separately reads `os.environ.get(f"{ctx.auto_envvar_prefix}_{self.name.upper()}")` without checking `ctx.env_map`.
   - *Fix*: Updated `Option.resolve_envvar_value` to check `os.environ.get(envvar) or ctx.env_map.get(envvar)`, restoring full `env_file` precedence for `auto_envvar_prefix` across inherited subcommand contexts.
2. **Click Command-Name Hyphen Normalization (`click-004`)**:
   - *Failure*: `test_alias_collision_and_empty_validation` expected `@cli.command()` on `def list_items()` to register command `"list_items"`, causing `cli.add_command(Command("dup"), aliases=["list_items"])` to pass instead of raising `ValueError` (`oracle` reward `0.8`).
   - *Root Cause*: Click's `@command()` decorator normalizes Python underscores to CLI hyphens (`"list-items"`).
   - *Fix*: Updated the collision test assertion to reference the canonical CLI command name `"list-items"`.
3. **Unescaped Escape Sequences in Blueprint Test String (`click-003`)**:
   - *Failure*: `SyntaxError: unterminated string literal` during pytest collection of `test_feature_json_help_formatter.py` (`oracle` reward `0.0`).
   - *Root Cause*: `\n` and `\f` inside a non-raw triple-quoted template string expanded into literal control bytes in the emitted test file.
   - *Fix*: Escaped `\\n` and `\\f` in the generator template and verified AST parsing cleanly across all generated tests.

