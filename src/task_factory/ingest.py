"""Repository ingestion, clean commit verification, and baseline test harvesting."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


class RepoIngestError(RuntimeError):
    """Raised when cloning, checking out, or verifying the baseline repo fails."""


def _run(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=merged_env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def ensure_clean_checkout(
    repo_url: str,
    dest_dir: Path,
    base_commit: str,
    tag: str | None = None,
) -> tuple[Path, str]:
    """Clone (if needed) and verify a pristine checkout at ``base_commit``.

    Returns the repository path and verified 40-character HEAD commit hash.
    """
    dest_dir = dest_dir.resolve()
    if not (dest_dir / ".git").exists():
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        clone_cmd = ["git", "clone", "--depth", "100", repo_url, str(dest_dir)]
        res = _run(clone_cmd, timeout=300)
        if res.returncode != 0:
            raise RepoIngestError(
                f"Failed to clone {repo_url}: {res.stderr.strip()}"
            )

    # Ensure clean working tree before switching commits.
    _run(["git", "reset", "--hard", "HEAD"], cwd=dest_dir)
    _run(["git", "clean", "-fd"], cwd=dest_dir)

    target_ref = base_commit
    co = _run(["git", "checkout", "--force", target_ref], cwd=dest_dir)
    if co.returncode != 0 and tag:
        _run(["git", "fetch", "--depth", "100", "origin", "tag", tag], cwd=dest_dir)
        co = _run(["git", "checkout", "--force", target_ref], cwd=dest_dir)
    if co.returncode != 0:
        raise RepoIngestError(
            f"Failed to checkout {target_ref} in {dest_dir}: {co.stderr.strip()}"
        )

    head_res = _run(["git", "rev-parse", "HEAD"], cwd=dest_dir)
    resolved_sha = head_res.stdout.strip()
    if len(resolved_sha) != 40 or not re.fullmatch(r"[0-9a-f]{40}", resolved_sha):
        raise RepoIngestError(f"Invalid HEAD SHA resolved: {resolved_sha!r}")

    if resolved_sha != base_commit:
        raise RepoIngestError(
            f"Checked out commit {resolved_sha} does not match expected {base_commit}"
        )

    status = _run(["git", "status", "--porcelain"], cwd=dest_dir)
    if status.stdout.strip():
        raise RepoIngestError(
            f"Repository at {dest_dir} is not clean:\n{status.stdout}"
        )

    return dest_dir, resolved_sha


def collect_baseline_tests(
    repo_dir: Path,
    python_executable: str | None = None,
    verify_pass: bool = False,
) -> tuple[list[str], int, int]:
    """Discover (and optionally run) baseline pytest tests at ``base_commit``.

    Returns ``(nodeids, passed_count, skipped_count)``.
    """
    py = python_executable or sys.executable
    # Ensure distribution metadata (e.g., importlib.metadata.version("click")) exists
    # in the target Python environment without polluting the repository working tree.
    meta_check = _run(
        [py, "-c", "import importlib.metadata; importlib.metadata.version('click')"],
        cwd=repo_dir,
        timeout=30,
    )
    if meta_check.returncode != 0:
        _run(
            [py, "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-e", str(repo_dir)],
            cwd=repo_dir,
            timeout=120,
        )

    py_env = {
        "PYTHONPATH": str((repo_dir / "src").resolve()),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    collect_res = _run(
        [py, "-m", "pytest", "--collect-only", "-q", "-m", "not stress"],
        cwd=repo_dir,
        env=py_env,
        timeout=180,
    )
    if collect_res.returncode != 0:
        raise RepoIngestError(
            f"pytest --collect-only failed:\n{collect_res.stdout}\n{collect_res.stderr}"
        )

    nodeids: list[str] = []
    for line in collect_res.stdout.splitlines():
        stripped = line.strip()
        if "::" in stripped and not stripped.startswith(("=", "-", "<")):
            nodeids.append(stripped)

    if not verify_pass:
        return nodeids, len(nodeids), 0

    run_res = _run(
        [py, "-m", "pytest", "-q", "--tb=short", "-m", "not stress"],
        cwd=repo_dir,
        env=py_env,
        timeout=300,
    )
    if run_res.returncode != 0:
        raise RepoIngestError(
            f"Baseline pytest suite failed at HEAD:\n{run_res.stdout[-2000:]}\n{run_res.stderr[-1000:]}"
        )

    passed = len(nodeids)
    skipped = 0
    m_pass = re.search(r"(\d+)\s+passed", run_res.stdout)
    if m_pass:
        passed = int(m_pass.group(1))
    m_skip = re.search(r"(\d+)\s+skipped", run_res.stdout)
    if m_skip:
        skipped = int(m_skip.group(1))

    return nodeids, passed, skipped
