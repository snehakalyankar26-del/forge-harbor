# ForgeHarbor System Architecture

## 1. End-to-End Pipeline Dataflow

```text
  pallets/click @ cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 (tag 8.5.1)
         │
         ▼
  [1. Repo Ingest & Baseline Verifier] (ingest.py)
     • Verifies clean git tree (`git status --porcelain == ""`) & exact 40-char SHA
     • Executes baseline `pytest` to harvest verified `pass_to_pass` nodeids
         │
         ▼
  [2. AST & Subsystem Cartographer] (analyzer.py)
     • Parses `src/click/*.py` via Python `ast` into `RepoCartography`
     • Maps public classes/functions to `tests/test_*.py`
     • Enforces `verify_symbols_absent_upstream()` (zero upstream collisions)
         │
         ▼
  [3. 5-Axis Orthogonal Planner] (planner.py)
     • Allocates 5 distinct VariationAxes across non-overlapping subsystems
     • Rejects duplicate axes or high symbol Jaccard overlap (> 0.25)
         │
         ▼
  [4. Synthesizer + Self-Repair Loop] (synthesizer.py & blueprints/)
     • Supports Live LLM mode (Gemini / OpenAI / Anthropic) with sandboxed self-repair
     • Supports Deterministic Blueprint mode for 100% reproducible CI/judging
         │
         ▼
  [5. Static Anti-Leakage Auditor] (leakage.py)
     • Blocks references to test filenames, test nodeids, `solution/`, `solve.sh`, diffs
         │
         ▼
  [6. Harbor v0.25.x Packager] (packager.py)
     • Emits `task.toml` (schema_version="1.4"), `instruction.md`, `environment/Dockerfile`
     • Emits `solution/solve.sh` + `solution/feature.patch`
     • Emits `tests/test.sh` + `tests/grade.py` + `tests/fail_to_pass.json` + `tests/pass_to_pass.json`
         │
         ▼
  [7. Validation Matrix & AST Mutator] (validator.py & mutator.py)
     • `harbor.models.task.config.TaskConfig` + `harbor.lint.lint_task` schema/layout gate
     • `nop` baseline pass (expected reward = 0.0; 0 regression failures)
     • `oracle` reference pass (expected reward = 1.0; all feature + regression pass)
     • AST semantic mutation testing (invert conditionals, flip comparisons, drop raises)
```

## 2. Module Responsibilities

| Module | File | Responsibility |
| :--- | :--- | :--- |
| **CLI** | `src/task_factory/cli.py` | Orchestrates `forge-harbor run-all` and serializes evidence artifacts. |
| **Models** | `src/task_factory/models.py` | Strict Pydantic v2 contracts for cartography, task specs, validation, and mutants. |
| **Ingest** | `src/task_factory/ingest.py` | Deterministic clone, checkout, clean-tree gate, and baseline pytest nodeid harvesting. |
| **Analyzer** | `src/task_factory/analyzer.py` | AST symbol extraction, test-surface mapping, and upstream symbol collision detection. |
| **Planner** | `src/task_factory/planner.py` | 5-axis orthogonality enforcement and Jaccard symbol overlap rejection. |
| **Leakage** | `src/task_factory/leakage.py` | Regex/AST static scan guaranteeing `instruction.md` contains zero test or patch leaks. |
| **Synthesizer** | `src/task_factory/synthesizer.py` | Multi-provider LLM synthesis with sandboxed self-repair + deterministic blueprint fallback. |
| **Packager** | `src/task_factory/packager.py` | Harbor v0.25.x compliant task writer and deterministic JUnit-based `grade.py` verifier. |
| **Validator** | `src/task_factory/validator.py` | Harbor schema/lint checker and dual `harbor run` / isolated worktree `nop` & `oracle` runner. |
| **Mutator** | `src/task_factory/mutator.py` | AST fault-injection mutator targeting patched lines and measuring test suite kill rate. |
