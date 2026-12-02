"""Static anti-leakage auditor for Harbor task instruction.md files."""

from __future__ import annotations

import re

from task_factory.models import LeakageFinding, LeakageReport, TaskSpec

_FORBIDDEN_LITERAL_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "solution-path-leak",
        "error",
        re.compile(r"(?:solution/solve\.sh|feature\.patch|/solution/|/tests/)", re.I),
    ),
    (
        "test-manifest-leak",
        "error",
        re.compile(r"(?:fail_to_pass\.json|pass_to_pass\.json|reward\.txt|test\.sh)", re.I),
    ),
    (
        "raw-diff-leak",
        "error",
        re.compile(r"(?:^diff --git |^@@ -\d+,\d+ \+\d+,\d+ @@)", re.M),
    ),
    (
        "pytest-nodeid-leak",
        "error",
        re.compile(r"tests/test_[a-zA-Z0-9_]+\.py::test_[a-zA-Z0-9_]+"),
    ),
]


def audit_instruction_leakage(task: TaskSpec) -> LeakageReport:
    """Scan ``instruction.md`` to ensure zero test/solution/patch leakage."""
    findings: list[LeakageFinding] = []
    text = task.instruction_md

    if not text.strip():
        findings.append(
            LeakageFinding(
                rule="empty-instruction",
                severity="error",
                detail="instruction.md must not be empty.",
            )
        )

    for rule, severity, pattern in _FORBIDDEN_LITERAL_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append(
                LeakageFinding(
                    rule=rule,
                    severity=severity,
                    detail=f"Forbidden reference found in instruction.md: {match.group(0)!r}",
                )
            )

    if task.feature_test_filename and task.feature_test_filename in text:
        findings.append(
            LeakageFinding(
                rule="feature-test-filename-leak",
                severity="error",
                detail=f"Feature test filename {task.feature_test_filename!r} leaked in instruction.md",
            )
        )

    for test_nodeid in task.fail_to_pass_tests:
        test_fn = test_nodeid.split("::")[-1]
        if test_fn and re.search(rf"\b{re.escape(test_fn)}\b", text):
            findings.append(
                LeakageFinding(
                    rule="test-function-name-leak",
                    severity="error",
                    detail=f"Test function name {test_fn!r} leaked in instruction.md",
                )
            )

    if len(text.splitlines()) < 10:
        findings.append(
            LeakageFinding(
                rule="underspecified-instruction",
                severity="warning",
                detail="instruction.md appears unusually short; verify all edge cases are specified.",
            )
        )

    has_error = any(f.severity == "error" for f in findings)
    return LeakageReport(task_id=task.task_id, passed=not has_error, findings=findings)
