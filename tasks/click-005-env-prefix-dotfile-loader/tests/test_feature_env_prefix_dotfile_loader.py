import os
import pytest
import click
from click.testing import CliRunner


def test_parse_env_file_formats_and_errors(tmp_path):
    env_p = tmp_path / ".env"
    env_p.write_text(
        "# Comment line\n"
        "\n"
        "PLAIN=hello world # inline comment\n"
        "export QUOTED_DOUBLE=\"line1\\nline2\\t\\\"ok\\\"\"\n"
        "QUOTED_SINGLE='literal # not comment'\n",
        encoding="utf-8",
    )
    parsed = click.parse_env_file(env_p)
    assert parsed == {
        "PLAIN": "hello world",
        "QUOTED_DOUBLE": 'line1\nline2\t"ok"',
        "QUOTED_SINGLE": "literal # not comment",
    }

    bad_p = tmp_path / "bad.env"
    bad_p.write_text("NO_EQUALS_HERE\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing '='"):
        click.parse_env_file(bad_p)

    with pytest.raises(FileNotFoundError):
        click.parse_env_file(tmp_path / "missing.env")


def test_context_env_file_precedence_and_non_mutation(tmp_path):
    base_env = tmp_path / ".env.base"
    base_env.write_text("APP_HOST=base.local\nAPP_PORT=8000\n", encoding="utf-8")
    local_env = tmp_path / ".env.local"
    local_env.write_text("APP_PORT=9000\n", encoding="utf-8")

    @click.command()
    @click.option("--host", envvar="APP_HOST", default="default.local")
    @click.option("--port", envvar="APP_PORT", type=int, default=80)
    @click.pass_context
    def cli(ctx, host, port):
        src_host = ctx.get_parameter_source("host").name
        src_port = ctx.get_parameter_source("port").name
        click.echo(f"{host}:{port}:{src_host}:{src_port}")

    runner = CliRunner()
    # 1. Multi-file layering without os.environ mutation
    res = runner.invoke(cli, [], env_file=[base_env, local_env])
    assert res.exit_code == 0, res.output
    assert res.output.strip() == "base.local:9000:ENVIRONMENT:ENVIRONMENT"
    assert "APP_HOST" not in os.environ
    assert "APP_PORT" not in os.environ

    # 2. os.environ beats env_file, CLI beats os.environ
    res2 = runner.invoke(
        cli,
        ["--port", "7777"],
        env={"APP_HOST": "real.env.local"},
        env_file=[base_env, local_env],
    )
    assert res2.exit_code == 0
    assert res2.output.strip() == "real.env.local:7777:ENVIRONMENT:COMMANDLINE"


def test_env_file_beats_default_map_and_inherits_to_subcommands(tmp_path):
    env_p = tmp_path / ".env"
    env_p.write_text("MYCLI_SUB_RETRIES=5\n", encoding="utf-8")

    @click.group(context_settings={"auto_envvar_prefix": "MYCLI", "env_file": env_p})
    def mycli():
        pass

    @mycli.command()
    @click.option("--retries", type=int, default=1)
    def sub(retries):
        click.echo(f"retries={retries}")

    runner = CliRunner()
    res = runner.invoke(mycli, ["sub"], default_map={"sub": {"retries": 2}})
    assert res.exit_code == 0, res.output
    assert res.output.strip() == "retries=5"
