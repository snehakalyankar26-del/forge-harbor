"""Unit tests for AST repository analyzer and upstream symbol verification."""

from pathlib import Path

from task_factory.analyzer import analyze_repository, verify_symbols_absent_upstream


def test_analyze_repository_and_upstream_check(tmp_path: Path):
    src = tmp_path / "src" / "demo"
    src.mkdir(parents=True)
    (src / "core.py").write_text(
        'class Existing:\n    """Docstring."""\n    def run(self, x: int) -> int:\n        return x\n',
        encoding="utf-8",
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_core.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    cart = analyze_repository(
        repo_dir=tmp_path,
        repo_url="https://github.com/example/demo",
        base_commit="0" * 40,
        tag="1.0.0",
        baseline_tests=["tests/test_core.py::test_ok"],
        passed_count=1,
    )
    assert cart.repo_name == "demo"
    assert len(cart.modules) == 1
    assert "Existing" in cart.modules[0].classes
    assert "tests/test_core.py" in cart.modules[0].mapped_test_files

    ok, collisions = verify_symbols_absent_upstream(tmp_path, ["brand_new_symbol"])
    assert ok is True
    assert collisions == []

    ok2, collisions2 = verify_symbols_absent_upstream(tmp_path, ["Existing", "run"])
    assert ok2 is False
    assert set(collisions2) == {"Existing", "run"}
