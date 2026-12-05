import click
from click._utils import UNSET


def test_layered_default_map_precedence_and_sources(runner):
    seen = {}

    @click.command()
    @click.option("--host", default="localhost")
    @click.option("--port", type=int, default=8000)
    @click.option("--region", default="us-east-1")
    @click.pass_context
    def serve(ctx, host, port, region):
        seen["host_src"] = ctx.get_parameter_source("host")
        seen["port_src"] = ctx.get_parameter_source("port")
        seen["layer_host"] = ctx.lookup_default_source("host")
        seen["layer_port"] = ctx.lookup_default_source("port")
        seen["layer_region"] = ctx.lookup_default_source("region")
        click.echo(f"{host}:{port}:{region}")

    res = runner.invoke(
        serve,
        [],
        default_map={"host": "override.local", "port": UNSET},
        default_map_layers=[
            {"host": "project.local", "port": 9000},
            {"host": "global.local", "port": 7000, "region": "eu-west-1"},
        ],
    )
    assert res.exit_code == 0
    assert res.output.strip() == "override.local:9000:eu-west-1"
    assert seen["host_src"] == click.ParameterSource.DEFAULT_MAP
    assert seen["port_src"] == click.ParameterSource.DEFAULT_MAP
    assert seen["layer_host"] == ("override.local", 0)
    assert seen["layer_port"] == (9000, 1)
    assert seen["layer_region"] == ("eu-west-1", 2)


def test_group_subcommand_inherits_wildcard_and_layers(runner):
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--format", "fmt", default="text")
    @click.option("--retries", type=int, default=1)
    def sync(fmt, retries):
        click.echo(f"{fmt}:{retries}")

    res = runner.invoke(
        cli,
        ["sync"],
        default_map={
            "*": {"fmt": "json", "retries": 2},
            "sync": {"retries": 5},
        },
        default_map_layers=[
            {"*": {"fmt": "yaml", "retries": 9}},
        ],
    )
    assert res.exit_code == 0
    assert res.output.strip() == "json:5"
