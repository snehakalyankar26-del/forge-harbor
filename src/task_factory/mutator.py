"""AST semantic mutation testing engine to prove test suite rigor."""

from __future__ import annotations

import ast
import copy
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from task_factory.models import MutantResult, MutationReport


_DIFF_FILE_RE = re.compile(r"^\+\+\+ b/(.+)$", re.M)
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.M)


def _extract_patched_line_ranges(patch_text: str) -> dict[str, set[int]]:
    """Return exact new-file line numbers added/modified (``+`` lines) per file."""
    added: dict[str, set[int]] = {}
    current_file: str | None = None
    new_lineno = 0
    in_hunk = False

    for line in patch_text.splitlines():
        m_file = _DIFF_FILE_RE.match(line)
        if m_file:
            current_file = m_file.group(1).strip()
            added.setdefault(current_file, set())
            in_hunk = False
            continue
        m_hunk = _DIFF_HUNK_RE.match(line)
        if m_hunk and current_file:
            new_lineno = int(m_hunk.group(1))
            in_hunk = True
            continue
        if not in_hunk or current_file is None:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added[current_file].add(new_lineno)
            new_lineno += 1
        elif line.startswith("-") and not line.startswith("---"):
            continue
        elif line.startswith("\\"):
            continue
        else:
            new_lineno += 1
    return added


def _in_ranges(lineno: int, lines: set[int]) -> bool:
    return lineno in lines


def generate_ast_mutants(
    repo_dir: Path,
    patch_text: str,
    max_mutants: int = 4,
) -> list[tuple[str, str, str, str]]:
    """Generate semantic AST mutants strictly inside lines added/modified by the patch.

    Returns list of ``(rel_path, mutation_kind, description, mutated_source)``.
    """
    patched_ranges = _extract_patched_line_ranges(patch_text)
    mutants: list[tuple[str, str, str, str]] = []

    for rel_path, ranges in patched_ranges.items():
        if not rel_path.endswith(".py") or not rel_path.startswith("src/"):
            continue
        target = repo_dir / rel_path
        if not target.is_file():
            continue
        source = target.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)

        for node in ast.walk(tree):
            if len(mutants) >= max_mutants:
                break
            lineno = getattr(node, "lineno", 0)
            if not _in_ranges(lineno, ranges):
                continue

            # Mutant 1: Invert an `if` branch condition inside patched code.
            if isinstance(node, ast.If) and not isinstance(node.test, ast.Constant):
                mutated_tree = copy.deepcopy(tree)
                for candidate in ast.walk(mutated_tree):
                    if (
                        isinstance(candidate, ast.If)
                        and getattr(candidate, "lineno", None) == lineno
                        and ast.dump(candidate.test) == ast.dump(node.test)
                    ):
                        candidate.test = ast.UnaryOp(op=ast.Not(), operand=candidate.test)
                        ast.fix_missing_locations(mutated_tree)
                        mutants.append(
                            (
                                rel_path,
                                "invert-conditional",
                                f"Negated `if` condition at {rel_path}:{lineno}",
                                ast.unparse(mutated_tree),
                            )
                        )
                        break

            if len(mutants) >= max_mutants:
                break

            # Mutant 2: Replace `raise ...` with `pass` inside patched validation logic.
            if isinstance(node, ast.Raise) and node.exc is not None:
                mutated_tree = copy.deepcopy(tree)
                replaced = False

                class _DropRaise(ast.NodeTransformer):
                    def visit_Raise(self, n: ast.Raise) -> ast.AST:
                        nonlocal replaced
                        if not replaced and getattr(n, "lineno", None) == lineno:
                            replaced = True
                            return ast.Pass()
                        return n

                mutated_tree = _DropRaise().visit(mutated_tree)
                if replaced:
                    ast.fix_missing_locations(mutated_tree)
                    mutants.append(
                        (
                            rel_path,
                            "drop-exception-raise",
                            f"Suppressed `raise` statement at {rel_path}:{lineno}",
                            ast.unparse(mutated_tree),
                        )
                    )

            if len(mutants) >= max_mutants:
                break

            # Mutant 3: Flip `==` / `!=` or `<` / `>` comparisons inside patched code.
            if isinstance(node, ast.Compare) and len(node.ops) == 1:
                op = node.ops[0]
                flip_map: dict[type[ast.cmpop], ast.cmpop] = {
                    ast.Eq: ast.NotEq(),
                    ast.NotEq: ast.Eq(),
                    ast.Lt: ast.GtE(),
                    ast.Gt: ast.LtE(),
                    ast.LtE: ast.Gt(),
                    ast.GtE: ast.Lt(),
                }
                if type(op) in flip_map:
                    mutated_tree = copy.deepcopy(tree)
                    for candidate in ast.walk(mutated_tree):
                        if (
                            isinstance(candidate, ast.Compare)
                            and getattr(candidate, "lineno", None) == lineno
                            and len(candidate.ops) == 1
                            and type(candidate.ops[0]) is type(op)
                        ):
                            candidate.ops[0] = flip_map[type(op)]
                            ast.fix_missing_locations(mutated_tree)
                            mutants.append(
                                (
                                    rel_path,
                                    "flip-comparison",
                                    f"Inverted comparison `{type(op).__name__}` at {rel_path}:{lineno}",
                                    ast.unparse(mutated_tree),
                                )
                            )
                            break

    return mutants


def run_mutation_testing(
    task_dir: Path,
    base_repo_dir: Path,
    python_executable: str | None = None,
    max_mutants: int = 4,
) -> MutationReport:
    """Apply oracle patch in an isolated copy, generate AST mutants, and verify kill rate."""
    py = python_executable or sys.executable
    task_dir = task_dir.resolve()
    base_repo_dir = base_repo_dir.resolve()
    task_id = task_dir.name
    patch_path = task_dir / "solution" / "feature.patch"
    patch_text = patch_path.read_text(encoding="utf-8")

    test_files = sorted((task_dir / "tests").glob("test_feature_*.py"))
    if not test_files:
        raise FileNotFoundError(f"No feature test file in {task_dir / 'tests'}")
    feature_test = test_files[0]

    tmp_root = Path(tempfile.mkdtemp(prefix=f"forge_mut_{task_id}_"))
    try:
        work_repo = tmp_root / "repo"
        subprocess.run(
            ["git", "clone", "--local", "--no-hardlinks", str(base_repo_dir), str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )
        apply_proc = subprocess.run(
            ["git", "apply", str(patch_path)],
            cwd=str(work_repo),
            capture_output=True,
            text=True,
        )
        if apply_proc.returncode != 0:
            raise RuntimeError(f"Failed to apply patch for mutation test: {apply_proc.stderr}")

        mutants = generate_ast_mutants(work_repo, patch_text, max_mutants=max_mutants)
        copied_test = work_repo / "tests" / feature_test.name
        shutil.copyfile(feature_test, copied_test)

        results: list[MutantResult] = []
        env = os.environ.copy()
        env["PYTHONPATH"] = str(work_repo / "src")
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"

        for idx, (rel_path, kind, desc, mutated_src) in enumerate(mutants, start=1):
            target = work_repo / rel_path
            original_src = target.read_text(encoding="utf-8")
            t0 = time.monotonic()
            try:
                target.write_text(mutated_src, encoding="utf-8")
                proc = subprocess.run(
                    [py, "-m", "pytest", str(copied_test), "-q", "--tb=line", "-o", "addopts="],
                    cwd=str(work_repo),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                failing = [
                    line.removeprefix("FAILED ").strip()
                    for line in proc.stdout.splitlines()
                    if line.startswith("FAILED ")
                ]
                killed = proc.returncode != 0
                results.append(
                    MutantResult(
                        mutant_id=f"{task_id}-M{idx}",
                        target_file=rel_path,
                        mutation_kind=kind,
                        description=desc,
                        killed=killed,
                        exit_code=proc.returncode,
                        duration_sec=round(time.monotonic() - t0, 3),
                        failing_tests=failing,
                    )
                )
            finally:
                target.write_text(original_src, encoding="utf-8")

        killed_count = sum(1 for r in results if r.killed)
        total = len(results)
        kill_rate = round(killed_count / total, 4) if total else 0.0
        return MutationReport(
            task_id=task_id,
            total_mutants=total,
            killed_mutants=killed_count,
            kill_rate=kill_rate,
            passed=total > 0 and killed_count == total,
            mutants=results,
        )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
