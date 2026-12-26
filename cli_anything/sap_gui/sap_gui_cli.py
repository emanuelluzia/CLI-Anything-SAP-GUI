"""Click commands shared by the console entry point and the interactive shell."""

import json
import os
import shlex
import sys
from dataclasses import dataclass
from importlib.metadata import version

import click

from .core import screen, table
from .core.export import export_grid, local_output
from .core.session import Selection, inventory, select_session
from .utils.sap_gui_backend import Backend, SapError

NAME = "cli-anything-sap-gui"


@dataclass
class State:
    selection: Selection
    backend: Backend


@click.group(invoke_without_command=True)
@click.option("--json", "as_json", is_flag=True, help="Write one JSON result to stdout.")
@click.option("--connection", type=click.IntRange(min=0), help="Zero-based connection index.")
@click.option("--session", type=click.IntRange(min=0), help="Zero-based session index.")
@click.option("--target", help="Require the session fingerprint from session info.")
@click.version_option(package_name=NAME)
@click.pass_context
def cli(ctx, as_json, connection, session, target):
    """Read an authenticated SAP GUI for Windows session. No command starts a REPL."""
    ctx.obj = State(Selection(connection, session, target), ctx.obj or Backend())
    if ctx.invoked_subcommand is None:
        if as_json:
            raise click.UsageError("Specify a command with --json.")
        ctx.invoke(repl)


@cli.group()
def session():
    """Discover sessions and verify the selected target."""


@session.command("list")
@click.pass_obj
def session_list(state):
    """List all connection and session indices without business data."""
    if state.selection != Selection():
        raise click.UsageError("Run session list without selection options.")
    with state.backend.application() as app:
        return inventory(app)


def _read(state, operation=None, *args):
    with state.backend.application() as app:
        current, metadata = select_session(app, state.selection)
        if operation is None:
            return metadata
        return {"target": metadata["target"], **operation(current, *args)}


@session.command("info")
@click.pass_obj
def session_info(state):
    """Read system, client, transaction and session fingerprint."""
    return _read(state)


@cli.group("screen")
def screen_group():
    """Discover active-window controls without reading their text."""


@screen_group.command("inspect")
@click.option("--limit", type=click.IntRange(1, 5000), default=500, show_default=True,
              help="Maximum number of components including the window.")
@click.pass_obj
def screen_inspect(state, limit):
    """Return IDs, parents, types and supported field properties."""
    return _read(state, screen.inspect, limit)


@cli.group("table")
def table_group():
    """Read visible rows or export an entire ALV grid."""


@table_group.command("read")
@click.argument("technical_id")
@click.option("--metadata-only", is_flag=True, help="List column IDs and counts without cell values.")
@click.option("--column", "columns", multiple=True,
              help="ALV column ID or classic zero-based index. Repeat up to 20 times.")
@click.option("--offset", type=click.IntRange(min=0), default=0, show_default=True,
              help="Rows to skip from the first visible row.")
@click.option("--limit", type=click.IntRange(1, table.MAX_ROWS), default=10, show_default=True,
              help="Maximum visible rows to return.")
@click.pass_obj
def table_read(state, technical_id, metadata_only, columns, offset, limit):
    """Read the active ALV grid or classic table by ID. Defaults to the first 20 columns."""
    if len(columns) > table.MAX_COLUMNS:
        raise click.UsageError("Specify at most 20 columns.")
    if metadata_only and (columns or offset or limit != 10):
        raise click.UsageError("Use --metadata-only without row or column filters.")
    return _read(state, table.read, technical_id, offset, limit, columns, metadata_only)


@table_group.command("export")
@click.argument("technical_id")
@click.option("--output", "-o", multiple=True, required=True, metavar="FILE",
              help="New local .json or .csv file. Repeat for both formats in one scan.")
@click.option("--column", "columns", multiple=True,
              help="ALV column ID. Repeat to select columns in order. Default: all columns.")
@click.pass_obj
def table_export(state, technical_id, output, columns):
    """Page through the ALV result, restore its position and save the rows."""
    for name in output:
        local_output(name)
    return _read(state, export_grid, technical_id, columns, output)


@cli.group()
def field():
    """Read individual text fields."""


@field.command("get")
@click.argument("technical_id")
@click.pass_obj
def field_get(state, technical_id):
    """Read one non-password text field using its SAP technical ID."""
    return _read(state, screen.field, technical_id)


@cli.group()
def status():
    """Read the main window status bar."""


@status.command("get")
@click.pass_obj
def status_get(state):
    """Return status text, message type, class and number."""
    return _read(state, screen.status)


@cli.command()
@click.pass_context
def repl(ctx):
    """Reuse one SAP attachment. With --json read one argument array per line."""
    from .utils.repl_skin import ReplSkin

    if ctx.find_root().default_map is not None:
        raise click.UsageError("Already in interactive mode.")
    defaults = vars(ctx.obj.selection)
    if ctx.parent.params["as_json"]:
        for line in sys.stdin:
            try:
                args = json.loads(line)
            except ValueError:
                raise click.UsageError("Expected one JSON argument array per line.") from None
            if (not isinstance(args, list) or not args
                    or not all(isinstance(a, str) for a in args)
                    or any(a in ("--help", "--version", "--json") for a in args)):
                raise click.UsageError("Expected command arguments without help or output flags.")
            rc = execute(["--json", *args], defaults, ctx.obj.backend)
            if rc:
                return rc
        return 0
    skin = ReplSkin("sap_gui", version=version(NAME), history_file=os.devnull)
    skin.section("SAP GUI | read only")
    skin.info("Type help for commands or quit to exit.")
    while True:
        try:
            line = skin.get_input(None)
        except (EOFError, KeyboardInterrupt):
            break
        if line in ("quit", "exit"):
            break
        if not line:
            continue
        try:
            args = shlex.split(line)
        except ValueError:
            skin.error("Check quoted arguments.")
            continue
        if line == "help":
            args = ["--help"]
        execute(args, defaults, ctx.obj.backend)


def _terminal(value):
    """Quote control characters from SAP without changing JSON field values."""
    return "".join(char if char.isprintable() else json.dumps(char)[1:-1]
                   for char in str(value))


def _display(data):
    if "connections" in data:
        if not data["connections"]:
            click.echo("No connections.")
        for row in data["connections"]:
            states = [f"{s['session']} ({'busy' if s['busy'] else 'idle'})"
                      for s in row["sessions"]]
            label = "scripting disabled" if row["disabled_by_server"] else ", ".join(states)
            click.echo(f"Connection {row['connection']} | sessions: {label or 'none'}")
    else:
        for key, value in data.items():
            if key == "components":
                for node in value:
                    kind = node["type"]
                    if "table_kind" in node:
                        kind += f" ({node['table_kind']})"
                    click.echo(f"{_terminal(kind):<22} {_terminal(node['id'])}")
            elif key == "rows":
                for row in value:
                    values = json.dumps(row["values"], ensure_ascii=False)
                    click.echo(f"{row['index']}: {_terminal(values)}")
            else:
                click.echo(f"{key}: {_terminal(value)}")


def execute(args, defaults=None, backend=None):
    as_json = "--json" in args
    try:
        data = cli.main(args=args, prog_name=NAME, standalone_mode=False,
                        default_map=defaults, obj=backend)
        if isinstance(data, int):
            return data
        if isinstance(data, dict):
            if as_json:
                click.echo(json.dumps({"ok": True, "data": data}))
            else:
                _display(data)
        return 0
    except click.ClickException as exc:
        # Click can echo sensitive arguments (including accidental pasted values).
        code, message, rc = "usage", "Invalid arguments. See --help for command syntax.", exc.exit_code
    except SapError as exc:
        code, message, rc = exc.code, str(exc), 1
    except click.Abort:
        code, message, rc = "aborted", "Command interrupted.", 130
    except Exception:
        # Fail closed on unexpected COM or dispatch errors.
        code, message, rc = "internal_error", "Unexpected error during the SAP read.", 1
    if as_json:
        click.echo(json.dumps({"ok": False, "error": {"code": code, "message": message}}))
    else:
        click.echo(f"{code}: {message}", err=True)
    return rc


def main():
    sys.exit(execute(sys.argv[1:]))


if __name__ == "__main__":
    main()
