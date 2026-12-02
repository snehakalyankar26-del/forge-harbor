import pytest
import click
from click.testing import CliRunner


def test_mutually_exclusive_conflict_raises_usage_error():
    @click.command()
    @click.option("--json", "fmt_json", is_flag=True, mutually_exclusive=["fmt_yaml"])
    @click.option("--yaml", "fmt_yaml", is_flag=True, mutually_exclusive=["fmt_json"])
    def cli(fmt_json, fmt_yaml):
        click.echo(f"{fmt_json}:{fmt_yaml}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--json", "--yaml"])
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output
    assert "--json" in res.output
    assert "--yaml" in res.output


def test_mutually_exclusive_allows_single_option_with_default():
    @click.command()
    @click.option("--fast", is_flag=True, default=False, mutually_exclusive=["thorough"])
    @click.option("--thorough", is_flag=True, default=True)
    def cli(fast, thorough):
        click.echo(f"{fast}:{thorough}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--fast"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:True"


def test_mutually_exclusive_detects_envvar_conflict():
    @click.command()
    @click.option("--token", envvar="API_TOKEN", mutually_exclusive=["keyfile"])
    @click.option("--keyfile", envvar="API_KEYFILE")
    def cli(token, keyfile):
        click.echo(f"{token}:{keyfile}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--keyfile", "/tmp/k"], env={"API_TOKEN": "secret"})
    assert res.exit_code == 2
    assert "mutually exclusive" in res.output


def test_requires_missing_dependency_fails_and_present_succeeds():
    @click.command()
    @click.option("--tls", is_flag=True, requires=["cert"])
    @click.option("--cert", default=None)
    def cli(tls, cert):
        click.echo(f"tls={tls} cert={cert}")

    runner = CliRunner()
    fail_res = runner.invoke(cli, ["--tls"])
    assert fail_res.exit_code == 2
    assert "requires" in fail_res.output
    assert "--cert" in fail_res.output

    ok_res = runner.invoke(cli, ["--tls", "--cert", "server.pem"])
    assert ok_res.exit_code == 0
    assert ok_res.output.strip() == "tls=True cert=server.pem"


def test_requires_satisfied_by_default_map():
    @click.command()
    @click.option("--tls", is_flag=True, requires=["cert"])
    @click.option("--cert", default=None)
    def cli(tls, cert):
        click.echo(f"tls={tls} cert={cert}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--tls"], default_map={"cert": "default.pem"})
    assert res.exit_code == 0
    assert res.output.strip() == "tls=True cert=default.pem"


def test_invalid_constraint_configuration_raises_value_error():
    with pytest.raises(ValueError, match="mutually exclusive with itself"):
        click.Option(["--a"], mutually_exclusive=["a"])

    with pytest.raises(ValueError, match="require itself"):
        click.Option(["--a"], requires=["a"])

    with pytest.raises(ValueError, match="both require and exclude"):
        click.Option(["--a"], mutually_exclusive=["b"], requires=["b"])


def test_to_info_dict_includes_constraints_only_when_set():
    plain = click.Option(["--plain"])
    assert "mutually_exclusive" not in plain.to_info_dict()
    assert "requires" not in plain.to_info_dict()

    constrained = click.Option(["--mode"], mutually_exclusive=["other"], requires=["target"])
    info = constrained.to_info_dict()
    assert info["mutually_exclusive"] == ["other"]
    assert info["requires"] == ["target"]
