import pytest
import click


def test_prompt_max_attempts_and_retry_message(runner):
    @click.command()
    def ask():
        val = click.prompt(
            "Count",
            type=int,
            max_attempts=2,
            retry_message="Try again ({attempt}/{max_attempts})",
        )
        click.echo(f"got={val}")

    ok = runner.invoke(ask, input="bad\n42\n")
    assert ok.exit_code == 0
    assert "Try again (1/2)" in ok.output
    assert "got=42" in ok.output

    fail = runner.invoke(ask, input="bad\nstill_bad\n")
    assert fail.exit_code == 2
    assert "Exceeded maximum prompt attempts (2)." in fail.output


def test_prompt_confirmation_mismatch_and_confirm_limits(runner):
    with pytest.raises(ValueError):
        click.prompt("X", max_attempts=0)
    with pytest.raises(ValueError):
        click.confirm("X", max_attempts=-1)

    @click.command()
    def pw():
        secret = click.prompt("Secret", confirmation_prompt=True, max_attempts=2)
        click.echo(secret)

    mismatch_fail = runner.invoke(pw, input="a\nb\na\nc\n")
    assert mismatch_fail.exit_code == 2
    assert "Exceeded maximum prompt attempts (2)." in mismatch_fail.output

    @click.command()
    @click.option("--port", prompt=True, type=int, prompt_max_attempts=2)
    def opt_cmd(port):
        click.echo(f"port={port}")

    opt_fail = runner.invoke(opt_cmd, input="x\ny\n")
    assert opt_fail.exit_code == 2
    assert "Exceeded maximum prompt attempts (2)." in opt_fail.output

    @click.command()
    def conf():
        ans = click.confirm("Proceed?", default=None, max_attempts=2, retry_message="Use y/n")
        click.echo(f"ans={ans}")

    conf_ok = runner.invoke(conf, input="maybe\nyes\n")
    assert conf_ok.exit_code == 0
    assert "Use y/n" in conf_ok.output
    assert "ans=True" in conf_ok.output

    conf_fail = runner.invoke(conf, input="maybe\nnope\n")
    assert conf_fail.exit_code == 2
