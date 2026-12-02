import json
import click
from click.testing import CliRunner


def test_help_json_option_on_command():
    @click.command(epilog="See docs for details.")
    @click.help_json_option()
    @click.argument("target")
    @click.option("--count", "-c", type=int, default=3, help="Repeat count.")
    @click.option("--secret", hidden=True)
    def deploy(target, count, secret):
        """Deploy an artifact."""
        click.echo(target)

    runner = CliRunner()
    res = runner.invoke(deploy, ["--help-json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)

    assert payload["name"] == "deploy"
    assert payload["help"] == "Deploy an artifact."
    assert payload["epilog"] == "See docs for details."
    assert "TARGET" in payload["usage"]
    assert len(payload["arguments"]) == 1
    assert payload["arguments"][0]["name"] == "target"
    assert payload["arguments"][0]["required"] is True

    opt_names = [o["name"] for o in payload["options"]]
    assert "count" in opt_names
    assert "secret" not in opt_names
    count_opt = next(o for o in payload["options"] if o["name"] == "count")
    assert count_opt["default"] == 3
    assert count_opt["type"] == "integer"


def test_group_get_help_dict_lists_visible_subcommands():
    @click.group()
    @click.help_json_option("--schema")
    def cli():
        """Root CLI."""

    @cli.command()
    def build():
        """Build project."""

    @cli.command(hidden=True)
    def internal():
        """Hidden."""

    @cli.command(deprecated=True)
    def legacy():
        """Old cmd."""

    runner = CliRunner()
    res = runner.invoke(cli, ["--schema"])
    assert res.exit_code == 0
    payload = json.loads(res.output)
    cmd_names = [c["name"] for c in payload["commands"]]
    assert cmd_names == ["build", "legacy"]
    legacy_entry = next(c for c in payload["commands"] if c["name"] == "legacy")
    assert legacy_entry["deprecated"] is True


def test_json_help_formatter_direct_and_compact_indent():
    fmt = click.JSONHelpFormatter(indent=None)
    fmt.set_metadata(name="app", usage="app [OPTIONS]", help_text="Hi", epilog=None, deprecated=False)
    fmt.add_option({"name": "verbose"})
    raw = fmt.getvalue()
    assert "\n" not in raw
    parsed = json.loads(raw)
    assert parsed["name"] == "app"
    assert parsed["options"] == [{"name": "verbose"}]


def test_command_format_help_json_truncates_form_feed():
    @click.command()
    def app():
        """First section.

        \f
        Secret maintainer notes.
        """

    with click.Context(app, info_name="app") as ctx:
        data = json.loads(ctx.get_help_json())
    assert "First section." in data["help"]
    assert "Secret maintainer notes" not in data["help"]
