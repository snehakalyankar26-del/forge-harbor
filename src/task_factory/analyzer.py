"""AST-driven repository cartography and upstream symbol verification."""

from __future__ import annotations

import ast
from pathlib import Path

from task_factory.models import ModuleCartography, RepoCartography, SymbolInfo


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = [a.arg for a in node.args.posonlyargs]
    if args:
        args.append("/")
    args.extend(a.arg for a in node.args.args)
    if node.args.vararg:
        args.append(f"*{node.args.vararg.arg}")
    elif node.args.kwonlyargs:
        args.append("*")
    args.extend(a.arg for a in node.args.kwonlyargs)
    if node.args.kwarg:
        args.append(f"**{node.args.kwarg.arg}")
    return f"({', '.join(args)})"


def _doc_first_line(node: ast.AST) -> str:
    doc = ast.get_docstring(node)  # type: ignore[arg-type]
    if not doc:
        return ""
    return doc.strip().splitlines()[0][:140]


def analyze_repository(
    repo_dir: Path,
    repo_url: str,
    base_commit: str,
    tag: str | None = None,
    baseline_tests: list[str] | None = None,
    passed_count: int = 0,
    skipped_count: int = 0,
) -> RepoCartography:
    """Parse Python source modules under ``src/`` using ``ast`` and map tests."""
    src_root = repo_dir / "src"
    if not src_root.is_dir():
        src_root = repo_dir

    tests_root = repo_dir / "tests"
    test_files = (
        sorted(p.relative_to(repo_dir).as_posix() for p in tests_root.rglob("test_*.py"))
        if tests_root.is_dir()
        else []
    )

    modules: list[ModuleCartography] = []
    for py_file in sorted(src_root.rglob("*.py")):
        rel_path = py_file.relative_to(repo_dir).as_posix()
        rel_mod = py_file.relative_to(src_root).with_suffix("")
        module_name = ".".join(rel_mod.parts)
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)

        classes: list[str] = []
        functions: list[str] = []
        symbols: list[SymbolInfo] = []

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                classes.append(node.name)
                symbols.append(
                    SymbolInfo(
                        name=node.name,
                        kind="class",
                        module=module_name,
                        file_path=rel_path,
                        lineno=node.lineno,
                        signature="()",
                        docstring_summary=_doc_first_line(node),
                    )
                )
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if child.name.startswith("_") and child.name != "__init__":
                            continue
                        symbols.append(
                            SymbolInfo(
                                name=f"{node.name}.{child.name}",
                                kind="method",
                                module=module_name,
                                file_path=rel_path,
                                lineno=child.lineno,
                                signature=_format_signature(child),
                                docstring_summary=_doc_first_line(child),
                            )
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    functions.append(node.name)
                    symbols.append(
                        SymbolInfo(
                            name=node.name,
                            kind="function",
                            module=module_name,
                            file_path=rel_path,
                            lineno=node.lineno,
                            signature=_format_signature(node),
                            docstring_summary=_doc_first_line(node),
                        )
                    )

        stem = py_file.stem.lstrip("_")
        mapped_tests = [
            tf
            for tf in test_files
            if stem in tf or (stem == "core" and ("basic" in tf or "commands" in tf or "options" in tf))
        ]

        modules.append(
            ModuleCartography(
                module_name=module_name,
                file_path=rel_path,
                loc=len(source.splitlines()),
                classes=classes,
                functions=functions,
                symbols=symbols,
                mapped_test_files=mapped_tests,
            )
        )

    repo_name = repo_url.rstrip("/").split("/")[-1].removesuffix(".git")
    return RepoCartography(
        repo_url=repo_url,
        repo_name=repo_name,
        base_commit=base_commit,
        tag=tag,
        modules=modules,
        baseline_tests=baseline_tests or [],
        baseline_passed_count=passed_count,
        baseline_skipped_count=skipped_count,
    )


def verify_symbols_absent_upstream(
    repo_dir: Path, new_symbols: list[str]
) -> tuple[bool, list[str]]:
    """Confirm proposed public symbols/APIs do not already exist at ``base_commit``."""
    src_root = repo_dir / "src"
    if not src_root.is_dir():
        src_root = repo_dir

    existing_defs: set[str] = set()
    for py_file in src_root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                existing_defs.add(node.name)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for arg in node.args.args + node.args.kwonlyargs:
                        existing_defs.add(arg.arg)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        existing_defs.add(target.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                existing_defs.add(node.target.id)

    collisions = [sym for sym in new_symbols if sym in existing_defs]
    return len(collisions) == 0, collisions
