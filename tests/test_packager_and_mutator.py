"""Unit tests for Harbor v0.25.x packager, grader reward formula, and AST mutator."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from task_factory.models import TaskSpec, VariationAxis
from task_factory.mutator import generate_ast_mutants
from task_factory.packager import package_harbor_task
from task_factory.validator import validate_harbor_schema_and_lint


def test_packager_produces_valid_harbor_layout(tmp_path: Path):
    task = TaskSpec(
        task_id="click-001-demo",
        slug="demo",
        title="Demo",
        variation_axis=VariationAxis.CROSS_PARAM_CONSTRAINTS,
        target_subsystem="core.Parameter",
        target_files=["src/click/core.py"],
        new_public_symbols=["demo_sym"],
        description="Demo task",
        instruction_md="# Demo\n" + "Requirement detail.\n" * 12,
        feature_patch="diff --git a/src/click/core.py b/src/click/core.py\n--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1,1 +1,2 @@\n+# demo\n",
        feature_test_filename="test_feature_demo.py",
        feature_test_code="def test_demo():\n    assert True\n",
        fail_to_pass_tests=["tests/test_feature_demo.py::test_demo"],
        pass_to_pass_tests=["tests/test_basic.py::test_hello"],
    )
    tdir = package_harbor_task(
        task=task,
        output_root=tmp_path,
        repo_url="https://github.com/pallets/click",
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        tag="8.5.1",
    )
    ok, findings = validate_harbor_schema_and_lint(tdir)
    assert ok is True, findings
    assert (tdir / "solution" / "solve.sh").is_file()
    assert (tdir / "solution" / "feature.patch").is_file()
    assert (tdir / "tests" / "fail_to_pass.json").is_file()
    assert (tdir / "tests" / "pass_to_pass.json").is_file()


def test_grade_py_enforces_hackathon_reward_formula(tmp_path: Path):
    task = TaskSpec(
        task_id="click-001-demo",
        slug="demo",
        title="Demo",
        variation_axis=VariationAxis.CROSS_PARAM_CONSTRAINTS,
        target_subsystem="core.Parameter",
        target_files=["src/click/core.py"],
        new_public_symbols=["demo_sym"],
        description="Demo task",
        instruction_md="# Demo\n" + "Requirement detail.\n" * 12,
        feature_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
        feature_test_filename="test_feature_demo.py",
        feature_test_code="def test_a(): pass\ndef test_b(): pass\n",
        fail_to_pass_tests=[
            "tests/test_feature_demo.py::test_a",
            "tests/test_feature_demo.py::test_b",
        ],
        pass_to_pass_tests=["tests/test_basic.py::test_existing"],
    )
    tdir = package_harbor_task(task, tmp_path, "https://github.com/pallets/click", "c" * 40, "8.5.1")
    tests_dir = tdir / "tests"
    out_dir = tmp_path / "out"

    # Case 1: 1/2 feature pass, 0 regression fail -> 0.5
    suite = ET.Element("testsuite")
    ET.SubElement(suite, "testcase", classname="tests.test_feature_demo", name="test_a")
    tc_b = ET.SubElement(suite, "testcase", classname="tests.test_feature_demo", name="test_b")
    ET.SubElement(tc_b, "failure", message="fail")
    ET.SubElement(suite, "testcase", classname="tests.test_basic", name="test_existing")
    junit = tmp_path / "junit1.xml"
    ET.ElementTree(suite).write(junit)

    subprocess.run([sys.executable, str(tests_dir / "grade.py"), str(tests_dir), str(junit), str(out_dir)], check=True)
    assert float((out_dir / "reward.txt").read_text().strip()) == 0.5

    # Case 2: All feature pass, 1 regression fail -> 0.0
    suite2 = ET.Element("testsuite")
    ET.SubElement(suite2, "testcase", classname="tests.test_feature_demo", name="test_a")
    ET.SubElement(suite2, "testcase", classname="tests.test_feature_demo", name="test_b")
    tc_reg = ET.SubElement(suite2, "testcase", classname="tests.test_basic", name="test_existing")
    ET.SubElement(tc_reg, "failure", message="regression")
    junit2 = tmp_path / "junit2.xml"
    ET.ElementTree(suite2).write(junit2)

    subprocess.run([sys.executable, str(tests_dir / "grade.py"), str(tests_dir), str(junit2), str(out_dir)], check=True)
    assert float((out_dir / "reward.txt").read_text().strip()) == 0.0


def test_ast_mutator_generates_mutants_in_patched_lines(tmp_path: Path):
    src = tmp_path / "src" / "click"
    src.mkdir(parents=True)
    (src / "demo.py").write_text(
        "def check(x):\n    if x == 1:\n        raise ValueError('bad')\n    return x\n",
        encoding="utf-8",
    )
    patch = (
        "diff --git a/src/click/demo.py b/src/click/demo.py\n"
        "--- a/src/click/demo.py\n"
        "+++ b/src/click/demo.py\n"
        "@@ -1,4 +1,4 @@\n"
        " def check(x):\n"
        "+    if x == 1:\n"
        "+        raise ValueError('bad')\n"
        "     return x\n"
    )
    mutants = generate_ast_mutants(tmp_path, patch, max_mutants=4)
    kinds = {m[1] for m in mutants}
    assert "invert-conditional" in kinds
    assert "drop-exception-raise" in kinds
    assert "flip-comparison" in kinds
