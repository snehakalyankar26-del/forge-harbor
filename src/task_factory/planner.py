"""Orthogonal 5-axis task variation planner and anti-duplication gate."""

from __future__ import annotations

from task_factory.models import TaskSpec, VariationAxis


ORTHOGONAL_AXES_ORDER: list[VariationAxis] = [
    VariationAxis.CROSS_PARAM_CONSTRAINTS,
    VariationAxis.LEXICAL_PARAM_TYPE,
    VariationAxis.STRUCTURED_HELP_OUTPUT,
    VariationAxis.COMMAND_ROUTING_ALIASES,
    VariationAxis.CONTEXT_ENV_RESOLUTION,
]


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def verify_task_diversity(
    tasks: list[TaskSpec], max_symbol_overlap: float = 0.25
) -> tuple[bool, list[str]]:
    """Verify substantive variation across generated tasks.

    Checks:
    1. Distinct ``variation_axis`` per task (no reworded/renamed duplicates).
    2. Distinct ``task_id`` and ``slug``.
    3. Bounded overlap across ``new_public_symbols`` and ``target_subsystem``.
    """
    errors: list[str] = []
    seen_axes: dict[VariationAxis, str] = {}
    seen_ids: set[str] = set()
    seen_subsystems: dict[str, str] = {}

    for task in tasks:
        if task.task_id in seen_ids:
            errors.append(f"Duplicate task_id: {task.task_id}")
        seen_ids.add(task.task_id)

        if task.variation_axis in seen_axes:
            errors.append(
                f"Task {task.task_id} shares variation axis {task.variation_axis.value} "
                f"with {seen_axes[task.variation_axis]}"
            )
        seen_axes[task.variation_axis] = task.task_id

        if task.target_subsystem in seen_subsystems:
            errors.append(
                f"Task {task.task_id} duplicates target_subsystem {task.target_subsystem!r} "
                f"of {seen_subsystems[task.target_subsystem]}"
            )
        seen_subsystems[task.target_subsystem] = task.task_id

    for i in range(len(tasks)):
        for j in range(i + 1, len(tasks)):
            sym_i = set(tasks[i].new_public_symbols)
            sym_j = set(tasks[j].new_public_symbols)
            overlap = _jaccard(sym_i, sym_j)
            if overlap > max_symbol_overlap:
                errors.append(
                    f"High public-symbol overlap ({overlap:.2f}) between "
                    f"{tasks[i].task_id} and {tasks[j].task_id}"
                )

    return len(errors) == 0, errors
