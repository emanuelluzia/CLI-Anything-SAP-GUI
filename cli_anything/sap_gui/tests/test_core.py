"""Offline tests with a deliberately small, read-only COM surface."""

import csv
import json
import sys
from io import StringIO
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest

from cli_anything.sap_gui import sap_gui_cli as cli
from cli_anything.sap_gui.core import screen
from cli_anything.sap_gui.core.session import inventory
from cli_anything.sap_gui.utils.sap_gui_backend import Backend, SapError

ROOT = "/app/con[0]/ses[0]"
WINDOW = ROOT + "/wnd[0]"
FIELD = WINDOW + "/usr/txtTEST"


def collection(*items):
    return Obj(Count=len(items), ElementAt=items.__getitem__)


@pytest.fixture
def model(monkeypatch):
    field = Obj(Id=FIELD, Type="GuiCTextField", ContainerType=False,
                Changeable=True, Name="TEST", Text="confidential")
    area = Obj(Id=WINDOW + "/usr", Type="GuiUserArea", ContainerType=True,
               Children=collection(field))
    bar = Obj(Id=WINDOW + "/sbar", Type="GuiStatusbar", ContainerType=False,
              Text="message", MessageType="S", MessageId="00", MessageNumber="001")
    window = Obj(Id=WINDOW, Type="GuiMainWindow", ContainerType=True,
                 Children=collection(area, bar))
    info = Obj(User="private-user", SystemSessionId="private-session", SessionNumber=1,
               SystemName="TST", Client="001", Transaction="TEST")
    lookup = {c.Id: c for c in (window, area, field, bar)}
    session = Obj(Id=ROOT, Busy=False, Info=info, ActiveWindow=window,
                  FindById=Mock(side_effect=lambda key, _: lookup.get(key)))
    connection = Obj(DisabledByServer=False, Sessions=collection(session))
    app = Obj(Connections=collection(connection))
    attach = Mock(return_value=app)
    monkeypatch.setattr(Backend, "_attach", attach)
    monkeypatch.setitem(sys.modules, "pywintypes", Obj(com_error=OSError))
    return Obj(app=app, connection=connection, session=session, info=info,
               field=field, bar=bar, attach=attach)


def invoke(capsys, *args, rc=0):
    assert cli.execute(["--json", *args]) == rc
    out, err = capsys.readouterr()
    assert err == ""
    assert "private-" not in out
    result = json.loads(out)
    assert result["ok"] == (rc == 0)
    return result["data" if not rc else "error"]


def test_inventory_skips_info_and_disabled_sessions(model):
    del model.session.Info
    model.app.Connections = collection(Obj(DisabledByServer=True), model.connection)
    rows = inventory(model.app)["connections"]
    assert rows[0]["sessions"] == []
    assert rows[1]["sessions"] == [{"session": 0, "busy": False}]


@pytest.mark.parametrize("condition", [
    "no_connection", "no_session", "ambiguous_connection", "ambiguous_session",
    "invalid_connection", "invalid_session", "busy", "scripting_disabled",
    "not_authenticated", "stale_target",
])
def test_selection_errors(model, capsys, condition):
    args = []
    if condition == "no_connection":
        model.app.Connections = collection()
    elif condition == "no_session":
        model.connection.Sessions = collection()
    elif condition == "ambiguous_connection":
        model.app.Connections = collection(model.connection, model.connection)
    elif condition == "ambiguous_session":
        model.connection.Sessions = collection(model.session, model.session)
    elif condition.startswith("invalid_"):
        args = ["--" + condition.split("_")[1], "1"]
    elif condition == "busy":
        model.session.Busy = True
        del model.session.Info
    elif condition == "scripting_disabled":
        model.connection.DisabledByServer = True
        del model.connection.Sessions
    elif condition == "not_authenticated":
        model.info.User = ""
    else:
        args = ["--target", "obsolete"]
    error = invoke(capsys, *args, "field", "get", FIELD, rc=1)
    assert error["code"] == condition
    model.session.FindById.assert_not_called()


def test_explicit_selection_and_fingerprint(model, capsys):
    model.app.Connections = collection(Obj(), model.connection)
    model.connection.Sessions = collection(Obj(), model.session)
    args = ["--connection", "1", "--session", "1"]
    meta = invoke(capsys, *args, "session", "info")
    assert meta["client"] == "001" and meta["session"] == 1
    model.info.Transaction = "OTHER"
    opts = args + ["--target", meta["target"]]
    assert invoke(capsys, *opts, "session", "info")["transaction"] == "OTHER"
    model.info.SystemSessionId = "new"
    assert invoke(capsys, *opts, "session", "info", rc=1)["code"] == "stale_target"


@pytest.mark.parametrize("limit,count,truncated", [(1, 1, True), (3, 3, True), (4, 4, False)])
def test_tree_limit(model, limit, count, truncated):
    result = screen.inspect(model.session, limit)
    assert result["truncated"] is truncated
    assert len(result["components"]) == result["count"] == count


def test_inspect_never_reads_text(model, capsys):
    del model.field.Text, model.bar.Text
    tree = invoke(capsys, "screen", "inspect")
    item = tree["components"][2]
    assert item["parent"] == WINDOW + "/usr"
    assert item["readable_field"] and item["changeable"] and item["name"] == "TEST"
    assert "value" not in item


@pytest.mark.parametrize("kind", ["GuiCTextField", "GuiTextField", "GuiOkCodeField"])
def test_field_relative_id_preserves_text(model, capsys, kind):
    model.field.Type = kind
    model.field.Text = "  São Paulo  "
    result = invoke(capsys, "field", "get", "wnd[0]/usr/txtTEST")
    assert result["value"] == model.field.Text and result["id"] == FIELD


@pytest.mark.parametrize("kind,code", [("GuiPasswordField", "protected_field"),
                                       ("GuiButton", "unsupported_control")])
def test_blocked_field_never_reads_text(model, capsys, kind, code):
    model.field.Type = kind
    del model.field.Text
    assert invoke(capsys, "field", "get", FIELD, rc=1)["code"] == code


def test_wrong_session_never_looked_up(model, capsys):
    other = FIELD.replace("ses[0]", "ses[2]")
    assert invoke(capsys, "field", "get", other, rc=1)["code"] == "wrong_window"
    model.session.FindById.assert_not_called()


def test_missing_field(model, capsys):
    assert invoke(capsys, "field", "get", FIELD + "x", rc=1)["code"] == "control_not_found"


def test_status_and_empty_text(model, capsys):
    model.bar.Text = ""
    data = invoke(capsys, "status", "get")
    assert data["text"] == "" and data["message_number"] == "001"


def test_modal_does_not_read_background_status(model, capsys):
    model.session.ActiveWindow.Type = "GuiModalWindow"
    assert invoke(capsys, "status", "get", rc=1)["code"] == "modal_window"
    model.session.FindById.assert_not_called()


def test_unexpected_error_is_private(model, capsys):
    model.session.FindById.side_effect = RuntimeError("private-description")
    assert invoke(capsys, "field", "get", FIELD, rc=1)["code"] == "internal_error"


def test_repl_reuses_commands(model, capsys, monkeypatch):
    lines = iter(["session list", "status get", "quit"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(lines))
    assert cli.execute([]) == 0
    text = capsys.readouterr().out
    assert "Connection 0" in text and "message_number: 001" in text
    model.attach.assert_called_once()


def test_json_repl_attaches_once(model, capsys, monkeypatch):
    commands = [["session", "list"], ["session", "info"], ["screen", "inspect"],
                ["field", "get", FIELD], ["status", "get"]]
    monkeypatch.setattr(sys, "stdin", StringIO("\n".join(map(json.dumps, commands))))
    assert cli.execute(["--json", "repl"]) == 0
    results = [json.loads(line)["data"] for line in capsys.readouterr().out.splitlines()]
    assert len(results) == 5 and len({item["target"] for item in results[1:]}) == 1
    assert results[3]["value"] == model.field.Text
    model.attach.assert_called_once()


@pytest.mark.parametrize("bad_line", ["{}", "[]", "invalid", '["--help"]', '["repl"]'])
def test_json_repl_stops_on_invalid_input(model, capsys, monkeypatch, bad_line):
    monkeypatch.setattr(sys, "stdin", StringIO(bad_line + '\n["session","info"]'))
    assert invoke(capsys, "repl", rc=2)["code"] == "usage"
    model.attach.assert_not_called()


def test_missing_backend(monkeypatch):
    monkeypatch.setitem(sys.modules, "win32com.client", None)
    with pytest.raises(SapError) as exc:
        with Backend().application():
            pytest.fail("Unexpected live access")
    assert exc.value.code == "backend_missing"


TABLE = WINDOW + "/usr/table"


@pytest.fixture
def grid(model):
    node = Obj(Id=TABLE, Type="GuiShell", SubType="GridView", ContainerType=False,
               RowCount=25, FirstVisibleRow=20, VisibleRowCount=8,
               ColumnOrder=collection("MATNR", "TEXT"),
               GetCellValue=Mock(side_effect=lambda row, col: f"{row}:{col}"))
    model.session.ActiveWindow.Children = collection(node)
    model.session.FindById.side_effect = lambda key, _: node if key == TABLE else None
    return node


@pytest.fixture
def classic(grid):
    grid.Type = "GuiTableControl"
    grid.VerticalScrollbar = Obj(Position=13)
    grid.Columns = collection(Obj(), Obj())
    grid.GetCell = Mock(return_value=Obj(Type="GuiTextField", Text=" 0001 "))
    return grid


@pytest.mark.parametrize("kind,subtype,family", [
    ("GuiShell", "GridView", "alv"), ("GuiGridView", "", "alv"),
    ("GuiTableControl", "", "classic"), ("GuiShell", "Tree", None),
])
def test_discover_table(grid, capsys, kind, subtype, family):
    grid.Type, grid.SubType = kind, subtype
    component = invoke(capsys, "screen", "inspect")["components"][1]
    assert component.get("table_kind") == family
    grid.GetCellValue.assert_not_called()


def test_metadata_alv(grid, capsys):
    data = invoke(capsys, "table", "read", TABLE, "--metadata-only")
    assert data["columns"] == ["MATNR", "TEXT"] and data["visible_row_count"] == 5
    assert "rows" not in data
    grid.GetCellValue.assert_not_called()


def test_alv_absolute_indices_and_order(grid, capsys):
    data = invoke(capsys, "table", "read", "wnd[0]/usr/table", "--offset", "3",
                  "--column", "TEXT", "--column", "MATNR")
    assert data["columns"] == ["TEXT", "MATNR"]
    assert [r["index"] for r in data["rows"]] == [23, 24]
    assert data["rows"][0]["values"]["TEXT"] == "23:TEXT"
    assert grid.GetCellValue.call_count == 4 and grid.FirstVisibleRow == 20
    assert data["rows_truncated"] and not data["columns_truncated"]


def test_alv_empty(grid, capsys):
    grid.RowCount = 0
    del grid.FirstVisibleRow
    data = invoke(capsys, "table", "read", TABLE)
    assert data["rows"] == [] and not data["rows_truncated"]
    grid.GetCellValue.assert_not_called()


def test_bounds(grid, capsys):
    grid.ColumnOrder = collection(*map(str, range(25)))
    data = invoke(capsys, "table", "read", TABLE, "--limit", "1")
    assert data["columns_truncated"] and grid.GetCellValue.call_count == 20
    assert len(data["rows"]) == 1


def test_outside_visible_rows(grid, capsys):
    assert invoke(capsys, "table", "read", TABLE, "--offset", "5")["rows"] == []
    grid.GetCellValue.assert_not_called()


@pytest.mark.parametrize("options", [
    ["--column", "unknown"], ["--column", "TEXT", "--column", "TEXT"],
])
def test_invalid_columns(grid, capsys, options):
    result = invoke(capsys, "table", "read", TABLE, *options, rc=1)
    assert result["code"] == "invalid_column"
    grid.GetCellValue.assert_not_called()


def test_classic_indices(classic, capsys):
    meta = invoke(capsys, "table", "read", TABLE, "--metadata-only")
    assert meta["columns"] == ["0", "1"]
    classic.GetCell.assert_not_called()
    result = invoke(capsys, "table", "read", TABLE, "--offset", "2", "--limit", "1",
                    "--column", "1")
    assert result["rows"] == [{"index": 15, "values": {"1": " 0001 "}}]
    classic.GetCell.assert_called_once_with(2, 1)
    assert classic.VerticalScrollbar.Position == 13


@pytest.mark.parametrize("kind,reason", [("GuiPasswordField", "protected_field"),
                                        ("GuiButton", "unsupported_control")])
def test_classic_omits_sensitive_cells(classic, capsys, kind, reason):
    classic.GetCell.side_effect = [Obj(Type=kind), Obj(Type="GuiCheckBox", Selected=False)]
    data = invoke(capsys, "table", "read", TABLE, "--limit", "1")
    assert data["rows"][0]["values"] == {"0": None, "1": False}
    assert data["skipped"] == [{"row": 13, "column": "0", "reason": reason}]


def test_changed_view_is_discarded(grid, capsys):
    def move(row, col):
        grid.FirstVisibleRow = 21
        return "private-value"
    grid.GetCellValue.side_effect = move
    assert invoke(capsys, "table", "read", TABLE, rc=1)["code"] == "changed_view"


def test_wrong_table_type(grid, capsys):
    grid.SubType = "Tree"
    assert invoke(capsys, "table", "read", TABLE, rc=1)["code"] == "unsupported_control"


def test_table_repl_reuses_attachment(grid, model, capsys, monkeypatch):
    commands = [["screen", "inspect"], ["table", "read", TABLE, "--metadata-only"],
                ["table", "read", TABLE, "--column", "TEXT", "--limit", "1"]]
    monkeypatch.setattr(sys, "stdin", StringIO("\n".join(map(json.dumps, commands))))
    assert cli.execute(["--json", "repl"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3 and json.loads(lines[-1])["data"]["rows"][0]["index"] == 20
    model.attach.assert_called_once()


def test_export_one_scan_both_formats(grid, capsys, tmp_path):
    grid.RowCount, grid.VisibleRowCount, grid.FirstVisibleRow = 357, 19, 7
    visited = []

    def cell(row, col):
        assert grid.FirstVisibleRow <= row < grid.FirstVisibleRow + 19
        visited.append((row, col))
        return f"{row:04d}" if col == "MATNR" else 'ação, "voo"\nlinha'

    grid.GetCellValue.side_effect = cell
    target = tmp_path / "private" / "flights.json"
    other = target.with_suffix(".csv")
    summary = invoke(capsys, "table", "export", TABLE, "-o", str(target), "-o", str(other))
    assert grid.FirstVisibleRow == 7 and summary["position_restored"]
    assert summary["pages"] == 19 and summary["rows_exported"] == 357
    assert visited == [(i, col) for i in range(357) for col in ("MATNR", "TEXT")]
    records = json.loads(target.read_text(encoding="utf-8"))
    with other.open(encoding="utf-8-sig", newline="") as handle:
        assert list(csv.DictReader(handle)) == records
    assert [r["MATNR"] for r in records] == [f"{i:04d}" for i in range(357)]
    assert records[-1]["TEXT"] == 'ação, "voo"\nlinha'


@pytest.mark.parametrize("fault", ["read", "layout", "interrupt"])
def test_export_failure_restores_and_discards(grid, model, tmp_path, fault):
    from cli_anything.sap_gui.core.export import export_grid

    def cell(row, col):
        if row == 9:
            if fault == "layout":
                grid.ColumnOrder = collection("TEXT", "MATNR")
            else:
                raise KeyboardInterrupt if fault == "interrupt" else RuntimeError
        return "value"

    grid.GetCellValue.side_effect = cell
    expected = {"read": RuntimeError, "layout": SapError, "interrupt": KeyboardInterrupt}
    with pytest.raises(expected[fault]):
        export_grid(model.session, TABLE, (), [tmp_path / "new.json", tmp_path / "new.csv"])
    assert grid.FirstVisibleRow == 20 and not list(tmp_path.iterdir())


@pytest.mark.parametrize("fault", ["stalled", "restore"])
def test_export_scroll_failure(grid, model, tmp_path, capsys, fault):
    class BrokenGrid:
        def __getattr__(self, name):
            return getattr(grid, name)

        @property
        def FirstVisibleRow(self):
            return grid.FirstVisibleRow

        @FirstVisibleRow.setter
        def FirstVisibleRow(self, value):
            if fault == "restore" and value != 20:
                grid.FirstVisibleRow = value

    model.session.FindById.side_effect = lambda *args: BrokenGrid()
    error = invoke(capsys, "table", "export", TABLE, "-o", str(tmp_path / "out.json"), rc=1)
    assert error["code"] == ("page_unavailable" if fault == "stalled" else "restore_failed")
    assert not list(tmp_path.iterdir())


def test_export_existing_file_is_untouched(grid, capsys, tmp_path):
    path = tmp_path / "keep.csv"
    path.write_text("keep", encoding="utf-8")
    error = invoke(capsys, "table", "export", TABLE, "-o", str(tmp_path / "out.json"),
                   "-o", str(path), rc=1)
    assert error["code"] == "output_exists" and path.read_text() == "keep"
    assert list(tmp_path.iterdir()) == [path]
    grid.GetCellValue.assert_not_called()


def test_export_empty_grid(grid, capsys, tmp_path):
    grid.RowCount = 0
    del grid.FirstVisibleRow
    path = tmp_path / "empty.json"
    result = invoke(capsys, "table", "export", TABLE, "-o", str(path))
    assert result["pages"] == 0 and json.loads(path.read_text()) == []


def test_csv_formula_escaping_and_selection(grid, capsys, tmp_path):
    grid.GetCellValue.side_effect = lambda row, col: "=1+2"
    path = tmp_path / "one.csv"
    invoke(capsys, "table", "export", TABLE, "--column", "TEXT", "-o", str(path))
    with path.open(encoding="utf-8-sig", newline="") as handle:
        assert list(csv.reader(handle)) == [["TEXT"]] + [["'=1+2"]] * 25


def test_export_classic_is_rejected(classic, capsys, tmp_path):
    error = invoke(capsys, "table", "export", TABLE, "-o", str(tmp_path / "out.json"), rc=1)
    assert error["code"] == "unsupported_control"
    classic.GetCell.assert_not_called()


@pytest.mark.parametrize("name", [
    r"\\example.invalid\share\out.csv", "//example.invalid/share/data.json",
    r"\\?\UNC\example.invalid\share\out.csv", "https://example.invalid/out.csv",
    "out.txt:stream.csv", "C:out.csv", "NUL.csv",
])
def test_unsafe_paths_rejected_before_access(name, model, capsys, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("An unsafe path was probed")

    with monkeypatch.context() as scope:
        scope.setattr("pathlib.Path.lstat", forbidden)
        error = invoke(capsys, "table", "export", TABLE, "-o", name, rc=1)
    assert error["code"] == "invalid_output"
    model.attach.assert_not_called()


def test_export_refuses_redirected_folder(model, capsys, tmp_path, monkeypatch):
    from pathlib import Path
    import stat

    original = Path.lstat
    folder = tmp_path / "redirect"

    def simulate_junction(path):
        if path == folder:
            return Obj(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        return original(path)

    monkeypatch.setattr(Path, "lstat", simulate_junction)
    result = invoke(capsys, "table", "export", TABLE, "-o", str(folder / "out.csv"), rc=1)
    assert result["code"] == "invalid_output"
    model.attach.assert_not_called()


def test_private_input_omitted_from_usage_error(model, capsys):
    error = invoke(capsys, "field", "get", FIELD, "private-pasted-value", rc=2)
    assert error["code"] == "usage"
    model.attach.assert_not_called()


def test_escape_terminal_sequences_but_preserve_json(model, capsys):
    model.bar.Text = "test\x1b[31m\nnext\x9d\u202e\\folder"
    assert cli.execute(["status", "get"]) == 0
    text = capsys.readouterr().out
    assert "\x1b" not in text and "test\\u001b[31m\\nnext" in text
    assert r"next\u009d\u202e\folder" in text
    assert invoke(capsys, "status", "get")["text"] == model.bar.Text


@pytest.mark.parametrize("value", ["＝1+2", " \ufeff+123", "＠SUM(1)", "\tdata", " -5"])
def test_csv_formula_prefixes(value):
    from cli_anything.sap_gui.core.export import _csv_text

    assert _csv_text(value) == "'" + value
