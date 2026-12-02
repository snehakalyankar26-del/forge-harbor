# ForgeHarbor — Autonomous Coding Task Factory for Harbor v0.25.x

[![Harbor Spec](https://img.shields.io/badge/Harbor-v0.25.x%20(schema%201.4)-0ea5e9.svg)](#harbor-v025x-compliance)
[![Target Repo](https://img.shields.io/badge/Target-pallets%2Fclick%20%40%208.5.1-22c55e.svg)](#pinned-target-repository)
[![Validation Matrix](https://img.shields.io/badge/Validation-5%2F5%20Tasks%20Pass%20(nop%3D0.0%2C%20oracle%3D1.0)-16a34a.svg)](#validation--mutation-evidence)
[![Mutation Kill Rate](https://img.shields.io/badge/AST%20Mutation%20Kill%20Rate-20%2F20%20(100%25)-8b5cf6.svg)](#validation--mutation-evidence)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate.svg)](LICENSE)

**ForgeHarbor** is an automated, AST-guided **Coding Task Factory** built for **Track 1 of the Innodata AI Hackathon**. Given a pinned open-source repository commit, ForgeHarbor maps its Python AST and test suite, plans **5 substantively orthogonal feature-development tasks**, enforces anti-leakage and upstream-absence gates, packages every task strictly to **Harbor v0.25.x**, and validates suite integrity through `nop` (`0.0`), `oracle` (`1.0`), and **AST semantic mutation testing (`100%` kill rate)**.

---

## Architecture

```text
  pallets/click @ cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 (tag 8.5.1)
         │
         ▼
  [1. Ingest]       Clean git verification + baseline pytest harvesting (2,350 passing tests)
         │
         ▼
  [2. AST Map]      Python ast symbol extraction + test mapping + upstream absence check
         │
         ▼
  [3. 5-Axis Plan]  Orthogonal subsystem assignment + Jaccard symbol-overlap gate (< 0.25)
         │
         ▼
  [4. Synthesize]   Live LLM (Gemini / OpenAI / Anthropic) + self-repair loop OR deterministic blueprints
         │
         ▼
  [5. Anti-Leak]    Static audit blocking test paths, nodeids, patch diffs & solution leaks in instruction.md
         │
         ▼
  [6. Package]      Harbor v0.25.x task dirs (task.toml 1.4, Dockerfile, solve.sh, test.sh, grade.py, JSON)
         │
         ▼
  [7. Validate]     harbor lint (0 findings) + nop (0.0) + oracle (1.0) + AST mutation testing (100% kill)
```

---

## Pinned Target Repository

- **Repository:** [`https://github.com/pallets/click`](https://github.com/pallets/click)
- **Release Tag:** `8.5.1`
- **Base Commit (40-char SHA):** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Baseline Test Suite:** `2,350 passed, 0 failed` (`108 skipped`, `1 xfailed`)

---

## Generated Task Suite (5 Orthogonal Axes)

| Task ID | Variation Axis | Target Subsystem | Summary |
| :--- | :--- | :--- | :--- |
| [`click-001-option-conflict-groups`](tasks/click-001-option-conflict-groups) | `cross_parameter_constraints` | `core.Parameter` & `Command.parse_args` | Declarative `mutually_exclusive` & `requires` constraints enforced by `ParameterSource`. |
| [`click-002-duration-param-type`](tasks/click-002-duration-param-type) | `lexical_parameter_type` | `types.Duration` & `click.__init__` | Lexical compound `Duration` (`ms/s/m/h/d/w`) `ParamType` with bounds & `as_seconds`. |
| [`click-003-json-help-formatter`](tasks/click-003-json-help-formatter) | `structured_help_output` | `formatting.JSONHelpFormatter` & `decorators` | Machine-readable `JSONHelpFormatter`, `format_help_json()`, and `@click.help_json_option`. |
| [`click-004-group-command-aliases`](tasks/click-004-group-command-aliases) | `command_routing_aliases` | `core.Group` & `Context` | First-class subcommand aliases, collision checks, help rendering & fuzzy typo hints. |
| [`click-005-env-prefix-dotfile-loader`](tasks/click-005-env-prefix-dotfile-loader) | `context_env_resolution` | `utils.parse_env_file` & `Context.env_map` | Non-mutating `.env` parsing & layered precedence across inherited subcommands. |

---

## Validation & Mutation Evidence

Every generated task package was validated end-to-end against `pallets/click @ 8.5.1` (`2,350` regression tests) and Harbor `v0.25.0`:

| Task ID | Harbor Lint | Leakage Audit | `nop` Reward | `oracle` Reward | F2P Passed | P2P Failed | AST Mutants Killed |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `click-001-option-conflict-groups` | 0 findings | Clean | `0.0` | `1.0` | `7 / 7` | `0` | `4 / 4 (100%)` |
| `click-002-duration-param-type` | 0 findings | Clean | `0.0` | `1.0` | `6 / 6` | `0` | `4 / 4 (100%)` |
| `click-003-json-help-formatter` | 0 findings | Clean | `0.0` | `1.0` | `4 / 4` | `0` | `4 / 4 (100%)` |
| `click-004-group-command-aliases` | 0 findings | Clean | `0.0` | `1.0` | `5 / 5` | `0` | `4 / 4 (100%)` |
| `click-005-env-prefix-dotfile-loader` | 0 findings | Clean | `0.0` | `1.0` | `3 / 3` | `0` | `4 / 4 (100%)` |

Full evidence files: [`validation_evidence/summary.json`](validation_evidence/summary.json), [`validation_evidence/harbor_lint_report.json`](validation_evidence/harbor_lint_report.json), [`validation_evidence/mutation_report.json`](validation_evidence/mutation_report.json), and [`validation_evidence/logs/`](validation_evidence/logs).

---

## Harbor v0.25.x Compliance

Each task directory under `tasks/` implements the exact Harbor v0.25.x package layout:

```text
tasks/<task-id>/
├── task.toml                  # schema_version = "1.4", [task], [metadata].base_commit, timeouts, resources
├── instruction.md             # Leak-free behavioral specification (only file shown to evaluated agent)
├── environment/
│   └── Dockerfile             # Pinned python:3.12.8-slim-bookworm, git checkout at base_commit, pytest==8.4.1
├── solution/
│   ├── solve.sh               # Oracle entrypoint applying /solution/feature.patch
│   └── feature.patch          # Verified unified git diff
└── tests/
    ├── test.sh                # Runs pytest on /tests/test_feature_*.py + /app/tests -> /logs/verifier/reward.txt
    ├── grade.py               # Implements exact Hackathon reward matrix (0.0 on any regression failure)
    ├── fail_to_pass.json      # New feature test nodeids
    ├── pass_to_pass.json      # Baseline regression test nodeids
    └── test_feature_*.py      # Feature verification suite
```

---

## Quickstart

### 1. Local Installation & End-to-End Run
```bash
pip install -e ".[harbor,llm,dev]" flit-core==3.12.0

# Run factory unit tests
pytest tests/ -v

# Run full automated pipeline (ingest -> AST cartography -> synthesis -> Harbor packaging -> validation -> mutation testing)
forge-harbor run-all --verify-baseline --mode blueprint

# Optional: run with live LLM synthesis + self-repair loop
export GEMINI_API_KEY="your-key"   # or OPENAI_API_KEY / ANTHROPIC_API_KEY
forge-harbor run-all --verify-baseline --mode auto
```

### 2. Harbor CLI Validation (with Docker running)
```bash
# Lint all 5 task packages against Harbor v0.25.x rules
harbor lint tasks/click-*

# Execute official Harbor baseline (nop) and reference (oracle) passes
harbor run -p tasks/click-001-option-conflict-groups -a nop -k 1 -o validation_evidence/harbor_trials/click-001_nop --no-delete -y
harbor run -p tasks/click-001-option-conflict-groups -a oracle -k 1 -o validation_evidence/harbor_trials/click-001_oracle --no-delete -y
```

### 3. Standardized Docker Execution (for Judges)
```bash
docker build -t forge-harbor:latest .
docker run --rm -v "$(pwd):/workspace" -v /var/run/docker.sock:/var/run/docker.sock forge-harbor:latest run-all --verify-baseline --mode blueprint
```

---

## Documentation
- [Technical Explanation](docs/TECHNICAL_EXPLANATION.md) — Design decisions, variation strategy, model declarations, and observed failure cases & fixes.
- [System Architecture](docs/ARCHITECTURE.md) — Stage-by-stage pipeline dataflow and module map.
- [Validation Report](docs/VALIDATION_REPORT.md) — Detailed test matrix, Harbor lint checks, and AST mutation results.
