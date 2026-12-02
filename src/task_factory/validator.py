"""Harbor v0.25.x schema, lint, nop/oracle matrix, and worktree validation engine."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from task_factory.analyzer import verify_symbols_absent_upstream
from task_factory.leakage import audit_instruction_leakage
from task_factory.models import (
    TaskSpec,
    TaskValidationSummary,
    ValidationPassResult,
)
from task_factory.mutator import run_mutation_testing


def validate_harbor_schema_and_lint(task_dir: Path) -> tuple[bool, list[dict[str, Any]]]:
    """Validate ``task.toml`` and task directory layout against ``harbor==0.25.*``."""
    try:
        import tomllib
        from harbor.lint.models import DEFAULT_RULES, LintConfig
        from harbor.lint.task import lint_task
        from harbor.models.task.config import TaskConfig

        raw = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
        TaskConfig.model_validate(raw)

        lint_section = raw.get("metadata", {}).get("harbor", {}).get("lint", {})
        lint_cfg = LintConfig.model_validate(lint_section)
        selected = lint_cfg.apply(set(DEFAULT_RULES))
        findings = lint_task(task_dir, selected_rules=selected)
        return len(findings) == 0, [f.model_dump(mode="json") for f in findings]
    except ImportError:
        # Built-in fallback validator if harbor is not installed in the active env.
        import tomllib

        required = [
            task_dir / "task.toml",
            task_dir / "instruction.md",
            task_dir / "environment" / "Dockerfile",
            task_dir / "solution" / "solve.sh",
            task_dir / "solution" / "feature.patch",
            task_dir / "tests" / "test.sh",
            task_dir / "tests" / "fail_to_pass.json",
            task_dir / "tests" / "pass_to_pass.json",
        ]
        missing = [str(p) for p in required if not p.is_file()]
        if missing:
            return False, [{"rule": "invalid-task-files", "message": f"Missing: {missing}"}]
        raw = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
        if raw.get("schema_version") != "1.4" or "base_commit" not in raw.get("metadata", {}):
            return False, [{"rule": "invalid-task-config", "message": "Missing schema_version=1.4 or metadata.base_commit"}]
        return True, []


def _docker_available() -> bool:
    if not shutil.which("docker") or not shutil.which("harbor"):
        return False
    res = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=15)
    return res.returncode == 0


def run_harbor_docker_pass(
    task_dir: Path,
    mode: str,
    evidence_logs_dir: Path,
) -> ValidationPassResult:
    """Execute ``harbor run -p <task_dir> -a <nop|oracle> -k 1 -o <out> --no-delete -y``."""
    out_dir = evidence_logs_dir / f"harbor_{task_dir.name}_{mode}"
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    expected_reward = 0.0 if mode == "nop" else 1.0
    t0 = time.monotonic()

    cmd = [
        "harbor",
        "run",
        "-p",
        str(task_dir),
        "-a",
        mode,
        "-k",
        "1",
        "-o",
        str(out_dir),
        "--no-delete",
        "-y",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    duration = round(time.monotonic() - t0, 3)

    log_path = evidence_logs_dir / f"{task_dir.name}_{mode}.log"
    log_path.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")

    details_files = list(out_dir.rglob("details.json"))
    reward_files = list(out_dir.rglob("reward.txt"))
    reward: float | None = None
    f2p_passed = f2p_total = p2p_passed = p2p_total = 0

    if details_files:
        d = json.loads(details_files[0].read_text(encoding="utf-8"))
        reward = float(d["reward"])
        f2p_passed = int(d["f2p_passed"])
        f2p_total = int(d["f2p_total"])
        p2p_passed = int(d["p2p_passed"])
        p2p_total = int(d["p2p_expected_count"])
    elif reward_files:
        reward = float(reward_files[0].read_text(encoding="utf-8").strip())

    passed = (
        proc.returncode == 0
        and reward is not None
        and abs(reward - expected_reward) < 1e-6
    )
    return ValidationPassResult(
        mode=mode,
        engine="harbor-docker",
        reward=reward,
        expected_reward=expected_reward,
        passed=passed,
        f2p_passed=f2p_passed,
        f2p_total=f2p_total,
        p2p_passed=p2p_passed,
        p2p_total=p2p_total,
        duration_sec=duration,
        log_path=str(log_path),
        error=None if passed else f"harbor exit={proc.returncode}, reward={reward}",
    )


def run_worktree_sandbox_pass(
    task_dir: Path,
    base_repo_dir: Path,
    mode: str,
    evidence_logs_dir: Path,
    python_executable: str | None = None,
) -> ValidationPassResult:
    """Run an isolated local sandbox pass executing ``grade.py`` with exact Harbor reward semantics."""
    py = python_executable or sys.executable
    task_dir = task_dir.resolve()
    base_repo_dir = base_repo_dir.resolve()
    evidence_logs_dir = evidence_logs_dir.resolve()
    expected_reward = 0.0 if mode == "nop" else 1.0
    tests_dir = task_dir / "tests"
    feature_tests = sorted(tests_dir.glob("test_feature_*.py"))
    if not feature_tests:
        raise FileNotFoundError(f"No feature test found in {tests_dir}")
    feature_test = feature_tests[0]

    tmp_root = Path(tempfile.mkdtemp(prefix=f"forge_val_{task_dir.name}_{mode}_"))
    t0 = time.monotonic()
    try:
        work_repo = tmp_root / "repo"
        verifier_out = tmp_root / "verifier"
        verifier_out.mkdir(parents=True, exist_ok=True)

        subprocess.run(
            ["git", "clone", "--local", "--no-hardlinks", str(base_repo_dir), str(work_repo)],
            check=True,
            capture_output=True,
            text=True,
        )

        if mode == "oracle":
            patch_path = task_dir / "solution" / "feature.patch"
            apply_proc = subprocess.run(
                ["git", "apply", str(patch_path)],
                cwd=str(work_repo),
                capture_output=True,
                text=True,
            )
            if apply_proc.returncode != 0:
                raise RuntimeError(f"git apply failed: {apply_proc.stderr}")

        copied_feature_test = work_repo / "tests" / feature_test.name
        shutil.copyfile(feature_test, copied_feature_test)

        junit_xml = verifier_out / "junit.xml"
        env = os.environ.copy()
        env["PYTHONPATH"] = str(work_repo / "src")
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"

        pytest_proc = subprocess.run(
            [
                py,
                "-m",
                "pytest",
                "-o",
                "addopts=-m 'not stress'",
                "-q",
                f"--junitxml={junit_xml}",
                str(work_repo / "tests"),
            ],
            cwd=str(work_repo),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )

        grade_proc = subprocess.run(
            [
                py,
                str(tests_dir / "grade.py"),
                str(tests_dir),
                str(junit_xml),
                str(verifier_out),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        duration = round(time.monotonic() - t0, 3)

        details = json.loads((verifier_out / "details.json").read_text(encoding="utf-8"))
        reward = float(details["reward"])

        evidence_logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = evidence_logs_dir / f"{task_dir.name}_{mode}.log"
        log_body = (
            f"=== ForgeHarbor Sandbox Validation ({mode}) ===\n"
            f"task_id: {task_dir.name}\n"
            f"engine: worktree-sandbox\n"
            f"pytest_exit_code: {pytest_proc.returncode}\n"
            f"grade_exit_code: {grade_proc.returncode}\n"
            f"reward: {reward} (expected: {expected_reward})\n"
            f"details: {json.dumps(details, indent=2)}\n\n"
            f"--- pytest stdout ---\n{pytest_proc.stdout}\n"
            f"--- pytest stderr ---\n{pytest_proc.stderr}\n"
        )
        log_path.write_text(log_body, encoding="utf-8")

        passed = (
            grade_proc.returncode == 0
            and abs(reward - expected_reward) < 1e-6
            and len(details.get("p2p_failed", [])) == 0
        )
        return ValidationPassResult(
            mode=mode,
            engine="worktree-sandbox",
            reward=reward,
            expected_reward=expected_reward,
            passed=passed,
            f2p_passed=int(details["f2p_passed"]),
            f2p_total=int(details["f2p_total"]),
            p2p_passed=int(details["p2p_passed"]),
            p2p_total=int(details["p2p_expected_count"]),
            duration_sec=duration,
            log_path=str(log_path),
            error=None if passed else f"reward={reward} != expected={expected_reward}",
        )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


def validate_task_package(
    task: TaskSpec,
    task_dir: Path,
    base_repo_dir: Path,
    evidence_logs_dir: Path,
    python_executable: str | None = None,
    prefer_harbor_docker: bool = False,
    run_mutations: bool = True,
) -> TaskValidationSummary:
    """Run full validation matrix on a Harbor task package."""
    schema_ok, lint_findings = validate_harbor_schema_and_lint(task_dir)
    leak_report = audit_instruction_leakage(task)
    upstream_ok, _ = verify_symbols_absent_upstream(base_repo_dir, task.new_public_symbols)

    use_docker = prefer_harbor_docker and _docker_available()
    if use_docker:
        nop_res = run_harbor_docker_pass(task_dir, "nop", evidence_logs_dir)
        oracle_res = run_harbor_docker_pass(task_dir, "oracle", evidence_logs_dir)
    else:
        nop_res = run_worktree_sandbox_pass(
            task_dir, base_repo_dir, "nop", evidence_logs_dir, python_executable
        )
        oracle_res = run_worktree_sandbox_pass(
            task_dir, base_repo_dir, "oracle", evidence_logs_dir, python_executable
        )

    mut_report = (
        run_mutation_testing(task_dir, base_repo_dir, python_executable)
        if run_mutations
        else None
    )

    overall = (
        schema_ok
        and leak_report.passed
        and upstream_ok
        and nop_res.passed
        and oracle_res.passed
        and (mut_report is None or mut_report.passed)
    )

    return TaskValidationSummary(
        task_id=task.task_id,
        task_dir=str(task_dir),
        harbor_schema_valid=schema_ok,
        harbor_lint_findings=lint_findings,
        leakage_passed=leak_report.passed,
        upstream_absent=upstream_ok,
        nop_result=nop_res,
        oracle_result=oracle_res,
        mutation_report=mut_report,
        overall_valid=overall,
    )
