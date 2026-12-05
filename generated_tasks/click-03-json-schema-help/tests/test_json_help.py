import enum
import json
from pathlib import Path
import click


class FormatMode(enum.Enum):
    FAST = "fast"
    SAFE = "safe"


def test_json_help_handles_enums_paths_callables_and_hidden():
    @click.command()
    @click.option("--mode", type=click.Choice(FormatMode), default=FormatMode.FAST)
    @click.option("--out", type=click.Path(), default=Path("out.json"))
    @click.option("--token", default=lambda: "secret")
    @click.option("--internal", hidden=True, default="dbg")
    def build(mode, out, token, internal):
        """Build artifacts."""

    with click.Context(build, info_name="build") as ctx:
        payload = json.loads(ctx.get_help_json())
        assert payload["name"] == "build"
        assert payload["help"] == "Build artifacts."
        names = [p["name"] for p in payload["params"]]
        assert "mode" in names
        assert "internal" not in names

        mode_entry = next(p for p in payload["params"] if p["name"] == "mode")
        assert mode_entry["default"] == "FAST"
        assert mode_entry["type"]["choices"] == ["FAST", "SAFE"]

        token_entry = next(p for p in payload["params"] if p["name"] == "token")
        assert token_entry["default"] == "(dynamic)"

        full = json.loads(ctx.get_help_json(include_hidden=True, indent=None))
        assert "internal" in [p["name"] for p in full["params"]]


def test_group_json_help_recursive_subcommands():
    @click.group()
    def root():
        """Root CLI."""

    @root.command()
    @click.argument("target")
    def deploy(target):
        """Deploy target."""

    @root.command("secret-cmd", hidden=True)
    def secret_cmd():
        """Hidden admin command."""

    with click.Context(root, info_name="app") as ctx:
        data = root.get_help_dict(ctx)
        assert "commands" in data
        assert list(data["commands"].keys()) == ["deploy"]
        assert data["commands"]["deploy"]["command_path"] == "app deploy"
        assert data["commands"]["deploy"]["params"][0]["name"] == "target"

        with_hidden = root.get_help_dict(ctx, include_hidden=True)
        assert "secret-cmd" in with_hidden["commands"] or "secret_cmd" in with_hidden["commands"]
