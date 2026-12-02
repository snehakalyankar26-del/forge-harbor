#!/usr/bin/env bash
set -euo pipefail

echo "=== ForgeHarbor Full Harbor v0.25.x Validation Suite ==="

echo "[1/3] Running ForgeHarbor unit tests..."
pytest tests/ -v

echo "[2/3] Running Harbor lint on all generated task packages..."
for task_dir in tasks/click-*; do
  echo "  -> harbor lint $task_dir"
  harbor lint "$task_dir"
done

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "[3/3] Docker detected. Running Harbor nop & oracle checks..."
  mkdir -p validation_evidence/harbor_trials
  for task_dir in tasks/click-*; do
    name="$(basename "$task_dir")"
    echo "  -> nop: $name"
    harbor run -p "$task_dir" -a nop -k 1 -o "validation_evidence/harbor_trials/${name}_nop" --no-delete -y
    echo "  -> oracle: $name"
    harbor run -p "$task_dir" -a oracle -k 1 -o "validation_evidence/harbor_trials/${name}_oracle" --no-delete -y
  done
else
  echo "[3/3] Docker daemon not available. Running ForgeHarbor isolated worktree + mutation suite..."
  forge-harbor run-all --verify-baseline --mode blueprint
fi

echo "=== Validation Complete ==="
