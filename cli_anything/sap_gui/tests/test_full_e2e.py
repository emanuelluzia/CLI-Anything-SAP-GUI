"""Run the installed CLI. Keep private SAP results out of test diagnostics."""

import csv
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Timer

import pytest


def _resolve_cli(name):
    path = shutil.which(name)
    if path:
        return [path]
    if os.environ.get("CLI_ANYTHING_FORCE_INSTALLED") == "1":
        raise RuntimeError(f"Install {name} and activate its virtual environment.")
    return [sys.executable, "-m", "cli_anything.sap_gui"]


class TestCLISubprocess:
    CLI_BASE = _resolve_cli("cli-anything-sap-gui")

    def run_cli(self, *args, stdin=None):
        try:
            return subprocess.run(self.CLI_BASE + list(args), capture_output=True,
                                  timeout=30, check=False, input=stdin)
        except subprocess.TimeoutExpired:
            pytest.fail("SAP CLI timeout. Check for attachment prompts.", pytrace=False)

    @pytest.mark.parametrize("command", [
        "", "session list", "session info", "screen inspect", "field get", "status get", "table read",
        "table export",
    ])
    def test_help(self, command):
        result = self.run_cli(*command.split(), "--help")
        assert result.returncode == 0
        assert b"Usage:" in result.stdout

    def test_usage_json(self):
        result = self.run_cli("--json", "screen", "inspect", "--limit", "0")
        assert result.returncode == 2
        assert json.loads(result.stdout)["error"]["code"] == "usage"

    def test_invalid_table_limit(self):
        result = self.run_cli("--json", "table", "read", "invalid", "--limit", "101")
        assert result.returncode == 2
        assert json.loads(result.stdout)["error"]["code"] == "usage"

    @contextmanager
    def reader(self, timeout=120):
        # One attached process for the entire workflow, including dynamic IDs.
        with subprocess.Popen(self.CLI_BASE + ["--json", "repl"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            timer = Timer(timeout, proc.kill)
            timer.start()

            def read(*args):
                proc.stdin.write(json.dumps(args).encode("ascii") + b"\n")
                proc.stdin.flush()
                try:
                    payload = json.loads(proc.stdout.readline())
                except ValueError:
                    pytest.fail("Missing JSON response or timeout.", pytrace=False)
                if not payload["ok"]:
                    pytest.fail("Read failed: " + payload["error"]["code"], pytrace=False)
                return payload["data"]

            try:
                yield read
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                finally:
                    timer.cancel()
            assert proc.returncode == 0

    def test_json_stream_error(self):
        result = self.run_cli("--json", "repl", stdin=b'["screen","inspect","--limit","0"]\n')
        assert result.returncode == 2
        assert json.loads(result.stdout)["error"]["code"] == "usage"

    @pytest.mark.live
    @pytest.mark.skipif(os.getenv("SAP_GUI_STUDY_TEST") != "1",
                        reason="Set SAP_GUI_STUDY_TEST=1 on the authorized desktop")
    def test_study_workflow(self):
        with self.reader() as read:
            self.verify_study_session(read)

    @pytest.mark.live
    @pytest.mark.skipif(os.getenv("SAP_GUI_STUDY_TEST") != "1" or not os.getenv("SAP_TABLE_ID"),
                        reason="Requires an explicitly selected study table and column")
    def test_study_table(self):
        table_id = os.environ["SAP_TABLE_ID"]
        column = os.environ.get("SAP_TABLE_COLUMN")
        family = os.environ.get("SAP_TABLE_KIND")
        if not column or family not in ("classic", "alv"):
            pytest.fail("Specify the authorized column and table kind.", pytrace=False)
        with self.reader() as read:
            # Default selection fails closed on ambiguous targets.
            info = read("session", "info")
            options = ["--target", info["target"]]
            nodes = read(*options, "screen", "inspect", "--limit", "5000")["components"]
            if not any(n["id"] == table_id and n.get("table_kind") == family for n in nodes):
                pytest.fail("Expected table not found on this screen.", pytrace=False)
            args = [*options, "table", "read", table_id]
            meta = read(*args, "--metadata-only")
            if column not in meta["columns"] or not meta["visible_row_count"] or "rows" in meta:
                pytest.fail("Check visible rows and column selection.", pytrace=False)
            result = read(*args, "--column", column, "--limit", "1")
            if (result["id"] != table_id or result["target"] != info["target"]
                    or result["table_kind"] != family or result["skipped"]
                    or len(result["rows"]) != 1
                    or result["rows"][0]["index"] != meta["first_visible_row"]
                    or list(result["rows"][0]["values"]) != [column]
                    or not isinstance(result["rows"][0]["values"][column], (str, bool))):
                pytest.fail("Table response failed validation.", pytrace=False)

    @pytest.mark.live
    @pytest.mark.skipif(os.getenv("SAP_GUI_SFLIGHT_TEST") != "1",
                        reason="Requires an authorized, filtered SFLIGHT result")
    def test_sflight_grid(self):
        """Check one cell, with a separate opt-in for exporting the full result."""
        def require(condition, message):
            if not condition:
                pytest.fail(message, pytrace=False)

        output_dir = os.getenv("SAP_GUI_SFLIGHT_EXPORT_DIR")
        with self.reader(timeout=600 if output_dir else 120) as read:
            connections = read("session", "list")["connections"]
            require(len(connections) == 1 and not connections[0]["disabled_by_server"],
                    "Expected one enabled study connection")
            sessions = connections[0]["sessions"]
            print(f"Sessions: {len(sessions)}", flush=True)
            candidates = []
            for item in sessions:
                if item["busy"]:
                    continue
                indices = ["--connection", "0", "--session", str(item["session"])]
                info = read(*indices, "session", "info")
                if info["transaction"].upper() in {"SE16N", "SE16", "SE16H", "SE16N_DISPLAY"}:
                    candidates.append([*indices, "--target", info["target"]])
            require(len(candidates) == 1, "Expected one idle SE16-family session")
            options = candidates[0]
            screen = read(*options, "screen", "inspect", "--limit", "5000")
            nodes = screen["components"]
            tables = [n for n in nodes if n.get("table_kind")]
            print(f"Nodes: {len(nodes)}, tables: {len(tables)}, "
                  f"ALV: {sum(n['table_kind'] == 'alv' for n in tables)}", flush=True)
            require(not screen["truncated"], "Incomplete screen inventory")
            matches = []
            for node in tables:
                if node["table_kind"] != "alv":
                    continue
                args = [*options, "table", "read", node["id"]]
                meta = read(*args, "--metadata-only")
                if {"CARRID", "CONNID", "FLDATE", "SEATSMAX"} <= set(meta["columns"]):
                    matches.append((args, meta))
            require(len(matches) == 1, "Expected a unique SFLIGHT column signature")
            args, meta = matches[0]
            print(f"ALV rows: {meta['row_count']}, visible: {meta['visible_row_count']}, "
                  f"columns: {meta['column_count']}", flush=True)
            require(meta["visible_row_count"] > 0 and "rows" not in meta, "Check visible rows")
            result = read(*args, "--column", "CARRID", "--limit", "1")
            require(result["target"] == options[-1] and result["id"] == meta["id"]
                    and result["table_kind"] == "alv" and not result["skipped"]
                    and len(result["rows"]) == 1 and result["columns"] == ["CARRID"],
                    "Unexpected table response")
            row = result["rows"][0]
            require(row["index"] == meta["first_visible_row"]
                    and list(row["values"]) == ["CARRID"]
                    and isinstance(row["values"]["CARRID"], str)
                    and bool(row["values"]["CARRID"].strip()), "Expected one nonempty carrier")
            require(read(*args, "--metadata-only") == meta, "Grid metadata changed")
            print("One nonempty CARRID verified. Grid metadata unchanged.")
            if output_dir:
                require(meta["row_count"] == 357, "Expected 357 filtered flights")
                folder = Path(output_dir)
                json_path = folder / "SFLIGHT.json"
                csv_path = folder / "SFLIGHT.csv"
                summary = read(*options, "table", "export", meta["id"],
                               "-o", str(json_path), "-o", str(csv_path))
                after = read(*args, "--metadata-only")
                require(after == meta and summary["position_restored"],
                        "The original ALV viewport was not restored")
                print(f"Pages: {summary['pages']}, first row before/after: "
                      f"{meta['first_visible_row']}/{after['first_visible_row']}", flush=True)
                records = json.loads(json_path.read_text(encoding="utf-8"))
                with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                    csv_rows = csv.DictReader(handle)
                    require(csv_rows.fieldnames == meta["columns"], "CSV header mismatch")
                    other = list(csv_rows)
                require(summary["target"] == meta["target"] and
                        len(records) == len(other) == summary["rows_exported"] == 357,
                        "Incomplete export")
                require(all(list(item) == meta["columns"] for item in records)
                        and other == records, "Different JSON and CSV content")
                keys = [tuple(item[k].strip() for k in ("CARRID", "CONNID", "FLDATE"))
                        for item in records]
                require(len(set(keys)) == 357 and all(all(key) for key in keys),
                        "Missing or duplicate flight keys")
                require(records[row["index"]]["CARRID"] == row["values"]["CARRID"],
                        "Initial sample did not match the export")
                print(f"Verified {len(keys)} unique keys and "
                      f"{len(keys) * len(meta['columns'])} matching cells.")

    def verify_study_session(self, read):
        """No field text or message content in assertion output."""
        def check(condition, description):
            if not condition:
                pytest.fail(description, pytrace=False)

        rows = read("session", "list")["connections"]
        check(len(rows) == 1 and not rows[0]["disabled_by_server"], "Need one connection")
        check(rows[0]["sessions"] == [{"session": 0, "busy": False}], "Need one idle session")
        indices = ["--connection", "0", "--session", "0"]
        info = read(*indices, "session", "info")
        check(all(info[k] for k in ("system", "client", "transaction", "target")), "Metadata")
        print("Session verified")
        options = indices + ["--target", info["target"]]

        def selected(*args):
            data = read(*options, *args)
            check(data["target"] == info["target"], "Unexpected session")
            return data

        screen = selected("screen", "inspect", "--limit", "5000")
        nodes = screen["components"]
        ids = {c["id"] for c in nodes}
        check(not screen["truncated"] and len(ids) == len(nodes) == screen["count"], "ID coverage")
        check(nodes[0]["id"] == screen["window"] and nodes[0]["parent"] is None, "Window root")
        check(all(n["parent"] in ids for n in nodes[1:]), "Missing parent")
        check(all("text" not in n and "value" not in n for n in nodes), "Unexpected values")
        print(f"Inspected {len(nodes)} controls, {len(set(n['type'] for n in nodes))} types")
        fields = [n for n in nodes if n["type"] == "GuiOkCodeField" and n["readable_field"]]
        check(len(fields) == 1, "Need one command input on the study screen")
        field = selected("field", "get", fields[0]["id"])
        check(field["id"] == fields[0]["id"] and field["type"] == fields[0]["type"]
              and isinstance(field["value"], str), "Command field lookup")
        print("Command input read as a string")
        status = selected("status", "get")
        check(any(n["id"] == status["id"] and n["type"] == "GuiStatusbar" for n in nodes),
              "Status bar missing from screen")
        check(all(isinstance(status[k], str) for k in
                  ("text", "message_id", "message_type", "message_number")), "Status schema")
        print("Status bar and message properties verified")
