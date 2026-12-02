# ForgeHarbor Validation & Mutation Testing Report

- **Target Repository:** `https://github.com/pallets/click`
- **Release Tag / Pinned Base Commit:** `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- **Harbor Specification:** `harbor==0.25.0` (`schema_version = "1.4"`)
- **Baseline Suite:** `2,350 passed`, `0 failed` (`108 platform-specific skipped`, `1 xfailed`)

## 1. Validation Matrix

| Task ID | Harbor Lint | Leakage Audit | Upstream Absent | `nop` Reward | `oracle` Reward | Feature Tests (F2P) | Regression Tests (P2P) | AST Mutants Killed |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `click-001-option-conflict-groups` | PASS (0 findings) | PASS | PASS | `0.0` | `1.0` | `7 / 7` | `2,350 pass / 0 fail` | `4 / 4 (100%)` |
| `click-002-duration-param-type` | PASS (0 findings) | PASS | PASS | `0.0` | `1.0` | `6 / 6` | `2,350 pass / 0 fail` | `4 / 4 (100%)` |
| `click-003-json-help-formatter` | PASS (0 findings) | PASS | PASS | `0.0` | `1.0` | `4 / 4` | `2,350 pass / 0 fail` | `4 / 4 (100%)` |
| `click-004-group-command-aliases` | PASS (0 findings) | PASS | PASS | `0.0` | `1.0` | `5 / 5` | `2,350 pass / 0 fail` | `4 / 4 (100%)` |
| `click-005-env-prefix-dotfile-loader` | PASS (0 findings) | PASS | PASS | `0.0` | `1.0` | `3 / 3` | `2,350 pass / 0 fail` | `4 / 4 (100%)` |

**Totals:** `5 / 5` valid Harbor tasks, `25 / 25` feature tests passing under oracle (`0 / 25` under baseline), `0` regressions across `11,750` regression test evaluations, and **`20 / 20` (100%) AST semantic mutants killed**.

## 2. Harbor CLI Verification

All 5 task packages were verified directly with `harbor==0.25.0`:

```bash
harbor lint tasks/click-001-option-conflict-groups \
            tasks/click-002-duration-param-type \
            tasks/click-003-json-help-formatter \
            tasks/click-004-group-command-aliases \
            tasks/click-005-env-prefix-dotfile-loader
# Exit code: 0 (0 findings)
```

In Docker-enabled environments, run the exact Harbor evaluation passes:

```bash
harbor run -p tasks/click-001-option-conflict-groups -a nop -k 1 -o validation_evidence/harbor_trials/click-001_nop --no-delete -y
harbor run -p tasks/click-001-option-conflict-groups -a oracle -k 1 -o validation_evidence/harbor_trials/click-001_oracle --no-delete -y
```

## 3. AST Mutation Testing Highlights

ForgeHarbor's AST mutator (`src/task_factory/mutator.py`) parses the exact `+` added lines in `solution/feature.patch` and injects semantic faults into `src/click/*.py`:
- **Condition negation (`invert-conditional`)** across constraint validators, bound checks, JSON filtering, alias resolution, and `.env` parsing.
- **Exception suppression (`drop-exception-raise`)** verifying that invalid configurations (e.g., alias collisions in `click-004`) trigger `ValueError` / `UsageError` assertions.

Machine-readable reports and raw execution logs are stored in:
- `validation_evidence/summary.json`
- `validation_evidence/harbor_lint_report.json`
- `validation_evidence/mutation_report.json`
- `validation_evidence/cartography.json`
- `validation_evidence/logs/*.log`
