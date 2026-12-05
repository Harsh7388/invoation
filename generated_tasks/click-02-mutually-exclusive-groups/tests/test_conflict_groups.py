import pytest
import click


def test_mutually_exclusive_cli_and_env_conflicts(runner):
    @click.command()
    @click.option("--json-out", is_flag=True, conflict_group="fmt", help="JSON output")
    @click.option("--yaml-out", is_flag=True, conflict_group="fmt", help="YAML output")
    @click.option("--toml-out", is_flag=True, conflict_group="fmt", envvar="USE_TOML")
    def export(json_out, yaml_out, toml_out):
        click.echo(f"{json_out}:{yaml_out}:{toml_out}")

    ok = runner.invoke(export, ["--json-out"])
    assert ok.exit_code == 0
    assert ok.output.strip() == "True:False:False"

    bad_pair = runner.invoke(export, ["--json-out", "--yaml-out"])
    assert bad_pair.exit_code == 2
    assert "--json-out" in bad_pair.output
    assert "--yaml-out" in bad_pair.output

    bad_env = runner.invoke(export, ["--json-out"], env={"USE_TOML": "1"})
    assert bad_env.exit_code == 2
    assert "--json-out" in bad_env.output

    bad_triple = runner.invoke(export, ["--json-out", "--yaml-out", "--toml-out"])
    assert bad_triple.exit_code == 2
    assert "fmt" in bad_triple.output


def test_conflict_group_ignores_defaults_and_repeated_same_option(runner):
    @click.command()
    @click.option("--tag", multiple=True, conflict_group="source")
    @click.option("--branch", default="main", conflict_group="source")
    def deploy(tag, branch):
        click.echo(f"tags={tag},branch={branch}")

    # Repeated same option must not conflict with itself; default on sibling must not conflict
    res = runner.invoke(deploy, ["--tag", "v1", "--tag", "v2"])
    assert res.exit_code == 0
    assert "tags=('v1', 'v2'),branch=main" in res.output

    # Explicit default_map on inactive sibling must not conflict with CLI choice
    res_map = runner.invoke(deploy, ["--tag", "v3"], default_map={"branch": "dev"})
    assert res_map.exit_code == 0


def test_conflict_group_help_validation_and_resilient_parsing(runner):
    with pytest.raises(TypeError):
        click.Option(["--alpha"], required=True, conflict_group="grp")

    @click.command()
    @click.option("--alpha", is_flag=True, conflict_group="mode", help="Alpha mode")
    @click.option("--beta", is_flag=True, conflict_group="mode", help="Beta mode")
    def cli(alpha, beta):
        pass

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "mutually exclusive: mode" in help_res.output

    with cli.make_context("cli", ["--alpha", "--beta"], resilient_parsing=True) as ctx:
        assert ctx.params["alpha"] is True
        assert ctx.params["beta"] is True
        assert cli.params[0].to_info_dict()["conflict_group"] == "mode"
