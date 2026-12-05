from datetime import timedelta
import pytest
import click


def test_duration_parsing_compounds_and_units():
    d = click.DURATION
    assert d.convert("500ms", None, None) == timedelta(milliseconds=500)
    assert d.convert("250us", None, None) == timedelta(microseconds=250)
    assert d.convert("1m30s", None, None) == timedelta(minutes=1, seconds=30)
    assert d.convert("1w 2d 3h", None, None) == timedelta(weeks=1, days=2, hours=3)
    assert d.convert("1.5H", None, None) == timedelta(hours=1, minutes=30)
    assert d.convert(12.5, None, None) == timedelta(seconds=12.5)
    assert d.convert(timedelta(seconds=42), None, None) == timedelta(seconds=42)


def test_duration_rejects_invalid_and_duplicate_units():
    d = click.DURATION
    for bad in ("", "   ", "ms", "10y", "1h2h", "10s!", True, False):
        with pytest.raises(click.BadParameter):
            d.convert(bad, None, None)


def test_duration_negative_guard_and_allow_negative():
    with pytest.raises(click.BadParameter):
        click.DURATION.convert("-5s", None, None)
    with pytest.raises(click.BadParameter):
        click.DURATION.convert(-3, None, None)

    signed = click.Duration(allow_negative=True)
    assert signed.convert("-1m30s", None, None) == timedelta(minutes=-1, seconds=-30)
    assert signed.convert("+15s", None, None) == timedelta(seconds=15)


def test_duration_bounds_open_closed_and_cli(runner):
    bounded = click.Duration(
        min=timedelta(seconds=5),
        max=timedelta(minutes=1),
        min_open=True,
        max_open=False,
    )
    with pytest.raises(click.BadParameter):
        bounded.convert("5s", None, None)
    assert bounded.convert("6s", None, None) == timedelta(seconds=6)
    assert bounded.convert("1m", None, None) == timedelta(minutes=1)
    with pytest.raises(click.BadParameter):
        bounded.convert("61s", None, None)

    @click.command()
    @click.option("--timeout", type=bounded, default="30s", help="Timeout window.")
    def cmd(timeout):
        click.echo(str(int(timeout.total_seconds())))

    res = runner.invoke(cmd, ["--timeout", "45s"])
    assert res.exit_code == 0
    assert res.output.strip() == "45"

    help_res = runner.invoke(cmd, ["--help"])
    assert "DURATION" in help_res.output
    assert "0:00:05 < x <= 0:01:00" in help_res.output

    info = bounded.to_info_dict()
    assert info["min_open"] is True
    assert info["max_open"] is False
    assert info["allow_negative"] is False
