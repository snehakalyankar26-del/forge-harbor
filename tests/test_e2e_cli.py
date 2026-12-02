"""Integration tests for ForgeHarbor CLI parser and end-to-end diversity/packaging."""

from task_factory.cli import _build_parser
from task_factory.models import SynthesisMode


def test_cli_parser_defaults():
    parser = _build_parser()
    args = parser.parse_args(["run-all"])
    assert args.command == "run-all"
    assert args.count == 5
    assert args.mode == SynthesisMode.AUTO.value
    assert args.base_commit == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
