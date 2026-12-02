import pytest
import click
from click.testing import CliRunner


def test_group_command_alias_dispatch_and_context_tracking():
    seen = []

    @click.group()
    @click.pass_context
    def cli(ctx):
        seen.append((ctx.invoked_subcommand, ctx.invoked_alias))

    @cli.command(aliases=["d", "dep"])
    @click.argument("env")
    def deploy(env):
        """Deploy to environment."""
        click.echo(f"deploying:{env}")

    runner = CliRunner()
    res1 = runner.invoke(cli, ["d", "prod"])
    assert res1.exit_code == 0
    assert res1.output.strip() == "deploying:prod"
    assert seen[-1] == ("deploy", "d")

    res2 = runner.invoke(cli, ["deploy", "stage"])
    assert res2.exit_code == 0
    assert seen[-1] == ("deploy", None)


def test_group_nested_subgroup_alias_and_list_aliases():
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["db"])
    def database():
        """Database commands."""

    @database.command(aliases=["m"])
    def migrate():
        click.echo("migrated")

    with click.Context(cli) as ctx:
        assert cli.list_aliases(ctx) == {"db": "database"}

    runner = CliRunner()
    res = runner.invoke(cli, ["db", "m"])
    assert res.exit_code == 0
    assert res.output.strip() == "migrated"


def test_alias_collision_and_empty_validation():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls"])
    def list_items():
        pass

    with pytest.raises(ValueError, match="already registered"):
        cli.add_command(click.Command("other"), aliases=["ls"])

    with pytest.raises(ValueError, match="collides with existing alias"):
        cli.add_command(click.Command("ls"))

    with pytest.raises(ValueError, match="collides with existing command"):
        cli.add_command(click.Command("dup"), aliases=["list-items"])

    with pytest.raises(ValueError, match="cannot be empty"):
        cli.add_command(click.Command("empty_alias"), aliases=["  "])


def test_alias_help_formatting_and_fuzzy_suggestion():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["co", "check"])
    def checkout():
        """Switch branches."""

    @cli.command()
    def status():
        """Show status."""

    runner = CliRunner()
    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "checkout (co, check)" in help_res.output
    assert "status" in help_res.output

    typo_res = runner.invoke(cli, ["chekc"])
    assert typo_res.exit_code == 2
    assert "check" in typo_res.output


def test_alias_with_token_normalize_func():
    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["rm"])
    def remove():
        click.echo("removed")

    runner = CliRunner()
    res = runner.invoke(cli, ["RM"])
    assert res.exit_code == 0
    assert res.output.strip() == "removed"
