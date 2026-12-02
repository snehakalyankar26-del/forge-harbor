"""Command-line interface for ForgeHarbor Task Factory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from task_factory.analyzer import analyze_repository
from task_factory.ingest import collect_baseline_tests, ensure_clean_checkout
from task_factory.models import SynthesisMode
from task_factory.packager import package_harbor_task
from task_factory.planner import verify_task_diversity
from task_factory.synthesizer import synthesize_tasks
from task_factory.validator import validate_task_package


DEFAULT_REPO_URL = "https://github.com/pallets/click"
DEFAULT_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
DEFAULT_TAG = "8.5.1"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forge-harbor",
        description="Automated Coding Task Factory producing Harbor v0.25.x benchmarks.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_all = sub.add_parser(
        "run-all",
        help="End-to-end ingest, AST analysis, synthesis, Harbor packaging, validation, and mutation testing.",
    )
    run_all.add_argument("--repo-url", default=DEFAULT_REPO_URL)
    run_all.add_argument("--base-commit", default=DEFAULT_BASE_COMMIT)
    run_all.add_argument("--tag", default=DEFAULT_TAG)
    run_all.add_argument("--repo-dir", type=Path, default=Path(".forge_workspace/click"))
    run_all.add_argument("--output-dir", type=Path, default=Path("tasks"))
    run_all.add_argument("--evidence-dir", type=Path, default=Path("validation_evidence"))
    run_all.add_argument("--count", type=int, default=5)
    run_all.add_argument(
        "--mode",
        choices=[m.value for m in SynthesisMode],
        default=SynthesisMode.AUTO.value,
    )
    run_all.add_argument("--llm-provider", default=None)
    run_all.add_argument("--llm-model", default=None)
    run_all.add_argument("--python-exec", default=sys.executable)
    run_all.add_argument("--verify-baseline", action="store_true")
    run_all.add_argument("--harbor-docker", action="store_true")
    run_all.add_argument("--skip-mutations", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "run-all":
        repo_dir, sha = ensure_clean_checkout(
            repo_url=args.repo_url,
            dest_dir=args.repo_dir,
            base_commit=args.base_commit,
            tag=args.tag,
        )
        nodeids, passed, skipped = collect_baseline_tests(
            repo_dir,
            python_executable=args.python_exec,
            verify_pass=args.verify_baseline,
        )
        cartography = analyze_repository(
            repo_dir=repo_dir,
            repo_url=args.repo_url,
            base_commit=sha,
            tag=args.tag,
            baseline_tests=nodeids,
            passed_count=passed,
            skipped_count=skipped,
        )

        args.evidence_dir.mkdir(parents=True, exist_ok=True)
        (args.evidence_dir / "cartography.json").write_text(
            cartography.model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )

        tasks = synthesize_tasks(
            cartography=cartography,
            base_repo_dir=repo_dir,
            count=args.count,
            mode=SynthesisMode(args.mode),
            llm_provider=args.llm_provider,
            llm_model=args.llm_model,
            python_executable=args.python_exec,
        )

        diverse, div_errors = verify_task_diversity(tasks)
        if not diverse:
            raise RuntimeError(f"Task diversity gate failed: {div_errors}")

        logs_dir = args.evidence_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        summaries = []
        lint_report = {}
        mutation_report = {}

        for task in tasks:
            task_dir = package_harbor_task(
                task=task,
                output_root=args.output_dir,
                repo_url=args.repo_url,
                base_commit=sha,
                tag=args.tag,
            )
            summary = validate_task_package(
                task=task,
                task_dir=task_dir,
                base_repo_dir=repo_dir,
                evidence_logs_dir=logs_dir,
                python_executable=args.python_exec,
                prefer_harbor_docker=args.harbor_docker,
                run_mutations=not args.skip_mutations,
            )
            summaries.append(summary.model_dump(mode="json"))
            lint_report[task.task_id] = {
                "harbor_schema_valid": summary.harbor_schema_valid,
                "findings": summary.harbor_lint_findings,
            }
            if summary.mutation_report:
                mutation_report[task.task_id] = summary.mutation_report.model_dump(mode="json")

        (args.evidence_dir / "summary.json").write_text(
            json.dumps(summaries, indent=2) + "\n",
            encoding="utf-8",
        )
        (args.evidence_dir / "harbor_lint_report.json").write_text(
            json.dumps(lint_report, indent=2) + "\n",
            encoding="utf-8",
        )
        (args.evidence_dir / "mutation_report.json").write_text(
            json.dumps(mutation_report, indent=2) + "\n",
            encoding="utf-8",
        )

        all_valid = all(s["overall_valid"] for s in summaries)
        print(
            json.dumps(
                {
                    "base_commit": sha,
                    "tasks_generated": len(summaries),
                    "all_valid": all_valid,
                    "results": [
                        {
                            "task_id": s["task_id"],
                            "nop_reward": s["nop_result"]["reward"] if s["nop_result"] else None,
                            "oracle_reward": s["oracle_result"]["reward"] if s["oracle_result"] else None,
                            "mutation_kill_rate": s["mutation_report"]["kill_rate"] if s["mutation_report"] else None,
                            "overall_valid": s["overall_valid"],
                        }
                        for s in summaries
                    ],
                },
                indent=2,
            )
        )
        return 0 if all_valid else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
