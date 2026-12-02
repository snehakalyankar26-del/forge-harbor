"""Harbor v0.25.x standardized task packager."""

from __future__ import annotations

import json
from pathlib import Path

import toml

from task_factory.models import TaskSpec


_GRADE_PY = '''"""Deterministic verifier grader for Harbor v0.25.x feature tasks."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def _bare_name(nodeid_or_name: str) -> str:
    return nodeid_or_name.split("::")[-1].split("[")[0].strip()


def main() -> int:
    tests_dir = Path(sys.argv[1])
    junit_path = Path(sys.argv[2])
    out_dir = Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)

    f2p_list: list[str] = json.loads((tests_dir / "fail_to_pass.json").read_text(encoding="utf-8"))
    p2p_list: list[str] = json.loads((tests_dir / "pass_to_pass.json").read_text(encoding="utf-8"))

    f2p_names = {_bare_name(x) for x in f2p_list}
    p2p_names = {_bare_name(x) for x in p2p_list}

    tree = ET.parse(junit_path)
    root = tree.getroot()

    f2p_passed: set[str] = set()
    f2p_failed: set[str] = set()
    p2p_passed = 0
    p2p_failed: list[str] = []

    for tc in root.iter("testcase"):
        name = tc.attrib.get("name", "")
        classname = tc.attrib.get("classname", "")
        bare = _bare_name(name)
        has_failure = tc.find("failure") is not None or tc.find("error") is not None
        is_skipped = tc.find("skipped") is not None

        is_feature_test = "test_feature_" in classname or bare in f2p_names
        if is_feature_test:
            if has_failure or is_skipped:
                f2p_failed.add(bare)
            else:
                f2p_passed.add(bare)
        else:
            if has_failure:
                p2p_failed.append(f"{classname}::{name}")
            elif not is_skipped:
                p2p_passed += 1

    f2p_total = len(f2p_names) if f2p_names else len(f2p_passed | f2p_failed)
    passed_count = len(f2p_passed & f2p_names) if f2p_names else len(f2p_passed)

    if p2p_failed:
        reward = 0.0
    elif f2p_total == 0:
        reward = 0.0
    elif passed_count >= f2p_total and not f2p_failed:
        reward = 1.0
    else:
        reward = round(passed_count / f2p_total, 6)

    (out_dir / "reward.txt").write_text(f"{reward}\\n", encoding="utf-8")
    (out_dir / "details.json").write_text(
        json.dumps(
            {
                "reward": reward,
                "f2p_passed": passed_count,
                "f2p_total": f2p_total,
                "f2p_failed": sorted(f2p_failed),
                "p2p_passed": p2p_passed,
                "p2p_expected_count": len(p2p_names),
                "p2p_failed": p2p_failed,
            },
            indent=2,
        )
        + "\\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _build_dockerfile(base_commit: str) -> str:
    return f"""FROM python:3.12.8-slim-bookworm

RUN apt-get update \\
    && apt-get install -y --no-install-recommends git less \\
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir flit-core==3.12.0 pytest==8.4.1

WORKDIR /app

RUN git clone https://github.com/pallets/click.git /app \\
    && git checkout --force {base_commit}

RUN pip install --no-cache-dir --no-build-isolation -e .
"""


def _build_solve_sh() -> str:
    return """#!/bin/bash
set -euo pipefail

cd /app
git apply --check /solution/feature.patch
git apply /solution/feature.patch
pip install --no-cache-dir --no-deps --no-build-isolation -e .
"""


def _build_test_sh(feature_test_filename: str) -> str:
    return f"""#!/bin/bash
set -u

mkdir -p /logs/verifier
cd /app

pytest \\
  -o addopts="-m 'not stress'" \\
  -q \\
  --junitxml=/logs/verifier/junit.xml \\
  /tests/{feature_test_filename} \\
  /app/tests || true

python /tests/grade.py /tests /logs/verifier/junit.xml /logs/verifier
"""


def _build_task_toml(
    task: TaskSpec,
    repo_url: str,
    base_commit: str,
    tag: str,
) -> str:
    data = {
        "schema_version": "1.4",
        "task": {
            "name": f"forge-harbor/{task.task_id}",
            "version": "0.1.0",
            "description": task.description,
            "keywords": [
                "click",
                "python",
                "cli",
                "feature-development",
                task.variation_axis.value,
            ],
        },
        "metadata": {
            "repo": repo_url,
            "tag": tag,
            "base_commit": base_commit,
            "language": "python",
            "test_runner": "pytest",
            "difficulty": task.difficulty,
            "category": "feature_development",
            "variation_axis": task.variation_axis.value,
            "target_subsystem": task.target_subsystem,
            "license": "BSD-3-Clause",
            "harbor": {
                "lint": {
                    "ignore": ["shared-verifier"],
                }
            },
        },
        "verifier": {
            "timeout_sec": 600.0,
        },
        "agent": {
            "timeout_sec": 900.0,
        },
        "environment": {
            "build_timeout_sec": 600.0,
            "cpus": 2,
            "memory_mb": 2048,
            "storage_mb": 4096,
        },
    }
    return toml.dumps(data)


def package_harbor_task(
    task: TaskSpec,
    output_root: Path,
    repo_url: str,
    base_commit: str,
    tag: str,
) -> Path:
    """Materialize a complete Harbor v0.25.x task package directory."""
    task_dir = output_root / task.task_id
    env_dir = task_dir / "environment"
    sol_dir = task_dir / "solution"
    tests_dir = task_dir / "tests"

    for d in (task_dir, env_dir, sol_dir, tests_dir):
        d.mkdir(parents=True, exist_ok=True)

    (task_dir / "task.toml").write_text(
        _build_task_toml(task, repo_url=repo_url, base_commit=base_commit, tag=tag),
        encoding="utf-8",
        newline="\n",
    )
    (task_dir / "instruction.md").write_text(
        task.instruction_md.rstrip() + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (task_dir / ".gitignore").write_text(
        ".git/\n__pycache__/\n*.pyc\n.pytest_cache/\n",
        encoding="utf-8",
        newline="\n",
    )

    (env_dir / "Dockerfile").write_text(
        _build_dockerfile(base_commit),
        encoding="utf-8",
        newline="\n",
    )

    (sol_dir / "feature.patch").write_text(
        task.feature_patch.rstrip("\n") + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (sol_dir / "solve.sh").write_text(
        _build_solve_sh(),
        encoding="utf-8",
        newline="\n",
    )

    (tests_dir / "test.sh").write_text(
        _build_test_sh(task.feature_test_filename),
        encoding="utf-8",
        newline="\n",
    )
    (tests_dir / "grade.py").write_text(
        _GRADE_PY,
        encoding="utf-8",
        newline="\n",
    )
    (tests_dir / task.feature_test_filename).write_text(
        task.feature_test_code.rstrip() + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (tests_dir / "fail_to_pass.json").write_text(
        json.dumps(task.fail_to_pass_tests, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (tests_dir / "pass_to_pass.json").write_text(
        json.dumps(task.pass_to_pass_tests, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    return task_dir
