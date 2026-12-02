"""Unit tests for orthogonal task diversity planner and anti-leakage auditor."""

from task_factory.leakage import audit_instruction_leakage
from task_factory.models import TaskSpec, VariationAxis
from task_factory.planner import verify_task_diversity


def _dummy_task(idx: int, axis: VariationAxis, subsystem: str, syms: list[str], instr: str) -> TaskSpec:
    return TaskSpec(
        task_id=f"click-{idx:03d}-slug-{idx}",
        slug=f"slug-{idx}",
        title=f"Task {idx}",
        variation_axis=axis,
        target_subsystem=subsystem,
        target_files=["src/click/core.py"],
        new_public_symbols=syms,
        description="desc",
        instruction_md=instr,
        feature_patch="diff --git a/x b/x\n",
        feature_test_filename=f"test_feature_slug_{idx}.py",
        feature_test_code="def test_x(): pass\n",
        fail_to_pass_tests=[f"tests/test_feature_slug_{idx}.py::test_x"],
        pass_to_pass_tests=[],
    )


def test_diversity_accepts_orthogonal_axes_and_rejects_duplicates():
    t1 = _dummy_task(1, VariationAxis.CROSS_PARAM_CONSTRAINTS, "subA", ["alpha"], "Line\n" * 12)
    t2 = _dummy_task(2, VariationAxis.LEXICAL_PARAM_TYPE, "subB", ["beta"], "Line\n" * 12)
    ok, errs = verify_task_diversity([t1, t2])
    assert ok is True
    assert errs == []

    t_dup = _dummy_task(3, VariationAxis.CROSS_PARAM_CONSTRAINTS, "subC", ["gamma"], "Line\n" * 12)
    ok_dup, errs_dup = verify_task_diversity([t1, t_dup])
    assert ok_dup is False
    assert any("variation axis" in e for e in errs_dup)


def test_leakage_auditor_catches_forbidden_references():
    clean = _dummy_task(1, VariationAxis.CROSS_PARAM_CONSTRAINTS, "subA", ["alpha"], "# Spec\n" + "Detail\n" * 12)
    assert audit_instruction_leakage(clean).passed is True

    leaked_patch = _dummy_task(1, VariationAxis.CROSS_PARAM_CONSTRAINTS, "subA", ["alpha"], "Apply solution/solve.sh\n" * 5)
    rep = audit_instruction_leakage(leaked_patch)
    assert rep.passed is False
    assert any(f.rule == "solution-path-leak" for f in rep.findings)

    leaked_test = _dummy_task(1, VariationAxis.CROSS_PARAM_CONSTRAINTS, "subA", ["alpha"], "Must pass test_x\n" * 5)
    rep2 = audit_instruction_leakage(leaked_test)
    assert rep2.passed is False
    assert any(f.rule == "test-function-name-leak" for f in rep2.findings)
