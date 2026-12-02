"""Typed data models for the ForgeHarbor Task Factory pipeline."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class SynthesisMode(str, Enum):
    """How tasks and reference solutions are synthesized."""

    AUTO = "auto"
    LLM = "llm"
    BLUEPRINT = "blueprint"


class SymbolInfo(BaseModel):
    """Extracted public symbol from a Python module AST."""

    name: str
    kind: str  # "class" | "function" | "method"
    module: str
    file_path: str
    lineno: int
    signature: str
    docstring_summary: str = ""


class ModuleCartography(BaseModel):
    """AST summary of a single source module and its mapped test files."""

    module_name: str
    file_path: str
    loc: int
    classes: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    symbols: list[SymbolInfo] = Field(default_factory=list)
    mapped_test_files: list[str] = Field(default_factory=list)


class RepoCartography(BaseModel):
    """Complete AST & test-surface analysis of a pinned repository commit."""

    repo_url: str
    repo_name: str
    base_commit: str
    tag: str | None = None
    language: str = "python"
    test_runner: str = "pytest"
    modules: list[ModuleCartography] = Field(default_factory=list)
    baseline_tests: list[str] = Field(default_factory=list)
    baseline_passed_count: int = 0
    baseline_skipped_count: int = 0


class VariationAxis(str, Enum):
    """Orthogonal behavioral axes ensuring substantive task diversity."""

    CROSS_PARAM_CONSTRAINTS = "cross_parameter_constraints"
    LEXICAL_PARAM_TYPE = "lexical_parameter_type"
    STRUCTURED_HELP_OUTPUT = "structured_help_output"
    COMMAND_ROUTING_ALIASES = "command_routing_aliases"
    CONTEXT_ENV_RESOLUTION = "context_env_resolution"


class TaskSpec(BaseModel):
    """Blueprint/synthesized specification for a single Harbor feature task."""

    task_id: str
    slug: str
    title: str
    variation_axis: VariationAxis
    difficulty: str = "medium"
    target_subsystem: str
    target_files: list[str]
    new_public_symbols: list[str]
    description: str
    instruction_md: str
    feature_patch: str
    feature_test_filename: str
    feature_test_code: str
    fail_to_pass_tests: list[str]
    pass_to_pass_tests: list[str]
    expected_mutant_patterns: list[dict[str, str]] = Field(default_factory=list)
    synthesis_source: str = "blueprint"
    repair_attempts: int = 0


class LeakageFinding(BaseModel):
    """Single anti-leakage audit finding in instruction.md."""

    rule: str
    severity: str  # "error" | "warning"
    detail: str


class LeakageReport(BaseModel):
    """Result of scanning a generated task's instruction.md for leakage."""

    task_id: str
    passed: bool
    findings: list[LeakageFinding] = Field(default_factory=list)


class ValidationPassResult(BaseModel):
    """Result of running either a nop or oracle validation pass."""

    mode: str  # "nop" | "oracle"
    engine: str  # "harbor-docker" | "worktree-sandbox"
    reward: float | None
    expected_reward: float
    passed: bool
    f2p_passed: int
    f2p_total: int
    p2p_passed: int
    p2p_total: int
    duration_sec: float
    log_path: str
    error: str | None = None


class MutantResult(BaseModel):
    """Result of executing a single semantic AST mutant against feature tests."""

    mutant_id: str
    target_file: str
    mutation_kind: str
    description: str
    killed: bool
    exit_code: int
    duration_sec: float
    failing_tests: list[str] = Field(default_factory=list)


class MutationReport(BaseModel):
    """Aggregated AST mutation testing report for one task."""

    task_id: str
    total_mutants: int
    killed_mutants: int
    kill_rate: float
    passed: bool
    mutants: list[MutantResult] = Field(default_factory=list)


class TaskValidationSummary(BaseModel):
    """Full validation dossier for a packaged Harbor v0.25.x task."""

    task_id: str
    task_dir: str
    harbor_schema_valid: bool
    harbor_lint_findings: list[dict[str, Any]] = Field(default_factory=list)
    leakage_passed: bool
    upstream_absent: bool
    nop_result: ValidationPassResult | None = None
    oracle_result: ValidationPassResult | None = None
    mutation_report: MutationReport | None = None
    overall_valid: bool = False


class FactoryRunConfig(BaseModel):
    """Runtime configuration for generating and validating tasks."""

    repo_url: str = "https://github.com/pallets/click"
    base_commit: str = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    tag: str = "8.5.1"
    workspace_dir: Path = Path(".forge_workspace")
    output_dir: Path = Path("tasks")
    evidence_dir: Path = Path("validation_evidence")
    count: int = 5
    mode: SynthesisMode = SynthesisMode.AUTO
    llm_provider: str | None = None
    llm_model: str | None = None
    max_repairs: int = 3
    run_harbor_docker: bool = False
