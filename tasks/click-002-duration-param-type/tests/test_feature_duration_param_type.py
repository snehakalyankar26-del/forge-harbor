from datetime import timedelta
import pytest
import click
from click.testing import CliRunner


def test_duration_parses_single_and_compound_units():
    @click.command()
    @click.option("--timeout", type=click.DURATION)
    def cli(timeout):
        click.echo(f"{timeout.total_seconds()}")

    runner = CliRunner()
    for raw, expected_sec in [
        ("500ms", 0.5),
        ("30s", 30.0),
        ("2m", 120.0),
        ("1.5h", 5400.0),
        ("1h30m15s", 5415.0),
        ("1W 2D", 777600.0),
        ("45", 45.0),
    ]:
        res = runner.invoke(cli, ["--timeout", raw])
        assert res.exit_code == 0, res.output
        assert float(res.output.strip()) == pytest.approx(expected_sec)


def test_duration_as_seconds_and_disallow_bare_seconds():
    dt = click.Duration(as_seconds=True, allow_bare_seconds=False)
    assert dt.convert("2m30s", None, None) == pytest.approx(150.0)
    assert dt.convert(timedelta(minutes=1), None, None) == pytest.approx(60.0)

    with pytest.raises(click.BadParameter, match="unit"):
        dt.convert("30", None, None)
    with pytest.raises(click.BadParameter, match="unit"):
        dt.convert(30, None, None)


def test_duration_bounds_enforcement():
    dt = click.Duration(min_duration=timedelta(seconds=5), max_duration=60)
    assert dt.convert("5s", None, None) == timedelta(seconds=5)
    assert dt.convert("1m", None, None) == timedelta(seconds=60)

    with pytest.raises(click.BadParameter, match="smaller than minimum"):
        dt.convert("4s", None, None)
    with pytest.raises(click.BadParameter, match="larger than maximum"):
        dt.convert("61s", None, None)


def test_duration_rejects_invalid_and_duplicate_inputs():
    for bad in ["", "   ", "-5s", "10x", "1h2h", "1h bogus", "abc"]:
        with pytest.raises(click.BadParameter):
            click.DURATION.convert(bad, None, None)


def test_duration_invalid_constructor_bounds():
    with pytest.raises(ValueError, match="min_duration"):
        click.Duration(min_duration=10, max_duration=5)
    with pytest.raises(TypeError, match="Duration bound"):
        click.Duration(min_duration=True)


def test_duration_to_info_dict_and_none_passthrough():
    dt = click.Duration(min_duration=1, max_duration=timedelta(minutes=2), as_seconds=True)
    assert dt(None) is None
    assert dt.to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min_duration": 1.0,
        "max_duration": 120.0,
        "as_seconds": True,
        "allow_bare_seconds": True,
    }
