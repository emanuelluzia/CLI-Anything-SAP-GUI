# SAP GUI read core validation

## Plan

### ALV pagination and exports in 0.3.0

- Simulate a nonzero initial position, final page overlap, missing rows,
  stalled scrolling, failure during reads and failure to restore. Verify
  contiguous indices, exact text, column order and handling of existing files.
- Use one installed JSON REPL process for the authorized SFLIGHT test.
  Require 357 rows with the flight columns before starting. Compare both
  exports cell by cell, validate distinct flight keys and compare the original
  viewport and metadata after the read. Do not print SAP records.

### Table reads in 0.2.0

- SFLIGHT workflow: discover a single SE16-family result grid by its
  flight columns on the authorized connection. Check one visible CARRID
  cell and verify the grid, row range and column order remain unchanged.
  Keep the raw value and session details in memory only.

- Plan roughly 15 offline cases using synthetic ALV and dynpro controls.
  Check discovery, column selection, offset calculations after scrolling,
  row and column limits, empty tables, masked cells, errors and JSON output.
  Verify that metadata mode makes zero cell calls and never moves the view.
- Exercise installed help and an invalid limit without connecting to SAP.
- For each real control family, separately opt in with a known study table
  and one authorized column. Verify the selected ID, target, shape and
  first visible row in one process. Report no raw cell contents.

### Original read core

- `test_core.py` — approximately 24 offline cases. Exercise connection and
  session selection, busy and disabled states, missing targets and stale
  handles. Verify bounded traversal, active-window scoping, type checks
  before reading text, password rejection, empty values and status metadata.
  Check Click parsing, help, JSON errors, redaction and interactive commands.
- `test_full_e2e.py` — installed-command help and invalid input checks plus
  an opt-in study workflow. Resolve the executable from PATH. Require it
  when CLI_ANYTHING_FORCE_INSTALLED=1.
- For live testing, use exactly one idle authenticated study session. Run
  list → info → inspect → field get → status get. Compare session identity
  across processes and check schema, ID uniqueness, field lookup, status
  type and actual strings. Prefer the command input to avoid business fields.
  Capture JSON in memory. Do not print raw identifiers, values or messages.
  No exported documents or screen captures are needed.
- A live run must fail on an inaccessible backend or missing expected controls.
  Exercise unsafe conditions using doubles only. No writes or navigation.

## Reproduce

Activate the project's virtual environment after installing `.[test]`.
Run the first two lines for offline tests. Run the last two only when the
authorized study session is ready. Keep the active window unchanged and
review any SAP attachment prompt on the Windows desktop.

```powershell
$env:CLI_ANYTHING_FORCE_INSTALLED = '1'
python -m pytest -v --tb=no -m "not live"
$env:SAP_GUI_STUDY_TEST = '1'
python -m pytest -v -s --tb=line -m live cli_anything/sap_gui/tests/test_full_e2e.py
Remove-Item Env:SAP_GUI_STUDY_TEST
```

## Release candidate 0.3.1

96 offline tests passed on Windows with the installed command required.
The 15 additional cases check unsafe output destinations, redirected folders,
CSV prefixes, terminal escaping and private usage errors. The three live
workflows were explicitly deselected. The earlier live results below
describe previous builds. They do not certify the 0.3.1 changes on SAP.

## Results for 0.3.0

The installed executable passed 81 offline tests, including the simulated
357-row scan with a nonzero starting row, overlap on the last page, intentional
interruptions, failed restoration and CSV quoting. Three live cases were
excluded from that run.

The opt-in full SFLIGHT run passed in 14.73 seconds using one installed
JSON REPL. It read 357 rows and 13 columns across 19 pages. All 357 flight
keys (CARRID, CONNID, FLDATE) were populated and unique. The JSON and CSV
files agreed on column order and all 4,641 cells. The initial sampled carrier
matched its exported position. Metadata before and after the scan matched,
including first visible row 0. No classic table pagination was tested.

To repeat, use the SFLIGHT procedure below with the same record count
and set `$env:SAP_GUI_SFLIGHT_EXPORT_DIR = 'exports/new-run'` before pytest.
Use a fresh local directory and clear the variable in the finally block
with `Remove-Item Env:SAP_GUI_SFLIGHT_EXPORT_DIR`. This explicitly enables
vertical scrolling and writes SFLIGHT.json and SFLIGHT.csv. Omitting this
variable keeps the one-cell check.

## Results for 0.2.0

The installed executable passed the offline suite with
`CLI_ANYTHING_FORCE_INSTALLED=1` and `python -m pytest -m "not live" -q --tb=short`.
70 tests passed in 7.05 seconds in the latest offline run. Three live
workflows were deselected. The offline table cases use synthetic COM
objects. The wheel's 13 package files matched
the project files. The skill passed validation and pip check reported no
broken dependencies.

### Live ALV validation on SFLIGHT

The installed JSON REPL passed `test_sflight_grid` in 8.40 seconds on the
authorized study desktop. It found one ALV grid matching the expected
flight columns and read a nonempty CARRID string at the first visible row.
The response contained exactly one row and one column with no skipped
cells. The target, grid ID, row counts, viewport and column order matched
across metadata reads. The test did not navigate, change filters or scroll.
It did not compare all records or verify the filter predicate. Classic
dynpro controls remain unverified on a live system.

To repeat with a manually opened, populated SFLIGHT result, activate the
project environment and use one idle SE16-family session on the study
connection. Include CARRID, CONNID, FLDATE and SEATSMAX in the grid layout.
This test prints aggregate counts only. Review any SAP attachment prompt.

```powershell
$env:CLI_ANYTHING_FORCE_INSTALLED = '1'
$env:SAP_GUI_SFLIGHT_TEST = '1'
try {
    python -m pytest -q -s --tb=line cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_sflight_grid
} finally {
    Remove-Item Env:SAP_GUI_SFLIGHT_TEST
}
```

### Optional single-cell study test

Use one idle, authorized study session with a populated table. Obtain the
full control ID and family from `screen inspect` and a permitted column key
from `table read ID --metadata-only`. Substitute these values locally.
Run once per family with `alv` or `classic`. Do not include identifiers or
values in published logs. This test never navigates or scrolls.

```powershell
$env:CLI_ANYTHING_FORCE_INSTALLED = '1'
$env:SAP_GUI_STUDY_TEST = '1'
$env:SAP_TABLE_KIND = 'alv'
$env:SAP_TABLE_ID = 'FULL_CONTROL_ID'
$env:SAP_TABLE_COLUMN = 'COLUMN_KEY'
try {
    python -m pytest -q --tb=no -m live -k test_study_table
} finally {
    Remove-Item Env:SAP_GUI_STUDY_TEST,Env:SAP_TABLE_KIND,Env:SAP_TABLE_ID,Env:SAP_TABLE_COLUMN
}
```

## Historical results for 0.1.0 — 2026-12-20

Python 3.11.9, Click 8.5.1, pywin32 312, pytest 9.2.0 and SAP GUI 8.00 on
Windows. Installed the local project in editable mode. Forced the installed
entry point for subprocess tests. No module fallback was used.

- Offline run: 51 passed in 6.16 s (34 core, 8 CLI subprocess, 9 original
  probe). One live case deselected. No live access required.
- Initial live attempt reached its 45 s timeout while attachment prompts
  were pending. The five separate process calls subsequently passed in
  36.64 s, with repeated SAP prompts reported by the operator.
- Final live run: 1 passed in 6.09 s. One installed JSON REPL process served
  all five commands. A separate mock test verifies exactly one attachment.
  These timings include interaction and are not a performance benchmark.

| Observed live result | Verification |
| --- | --- |
| session list | One enabled connection with one idle session |
| session info | Populated system, client, transaction and target |
| screen inspect | 217 distinct IDs, 12 types, complete parent links, no truncation or control values |
| field get | Discovered command input resolved to the expected ID and type and returned a string |
| status get | Status bar ID matched inspection and all four message properties were strings |

No live passwords, business fields, alternate sessions, modal windows,
grids or write actions were exercised. The negative cases used doubles.
No raw SAP results or machine paths are included below.

<details>
<summary>Offline pytest results with local paths removed</summary>

```text
collected 52 items / 1 deselected / 51 selected

cli_anything/sap_gui/tests/test_core.py::test_inventory_skips_info_and_disabled_sessions PASSED [  1%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[no_connection] PASSED [  3%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[no_session] PASSED [  5%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[ambiguous_connection] PASSED [  7%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[ambiguous_session] PASSED [  9%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[invalid_connection] PASSED [ 11%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[invalid_session] PASSED [ 13%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[busy] PASSED [ 15%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[scripting_disabled] PASSED [ 17%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[not_authenticated] PASSED [ 19%]
cli_anything/sap_gui/tests/test_core.py::test_selection_errors[stale_target] PASSED [ 21%]
cli_anything/sap_gui/tests/test_core.py::test_explicit_selection_and_fingerprint PASSED [ 23%]
cli_anything/sap_gui/tests/test_core.py::test_tree_limit[1-1-True] PASSED [ 25%]
cli_anything/sap_gui/tests/test_core.py::test_tree_limit[3-3-True] PASSED [ 27%]
cli_anything/sap_gui/tests/test_core.py::test_tree_limit[4-4-False] PASSED [ 29%]
cli_anything/sap_gui/tests/test_core.py::test_inspect_never_reads_text PASSED [ 31%]
cli_anything/sap_gui/tests/test_core.py::test_field_relative_id_preserves_text[GuiCTextField] PASSED [ 33%]
cli_anything/sap_gui/tests/test_core.py::test_field_relative_id_preserves_text[GuiTextField] PASSED [ 35%]
cli_anything/sap_gui/tests/test_core.py::test_field_relative_id_preserves_text[GuiOkCodeField] PASSED [ 37%]
cli_anything/sap_gui/tests/test_core.py::test_blocked_field_never_reads_text[GuiPasswordField-protected_field] PASSED [ 39%]
cli_anything/sap_gui/tests/test_core.py::test_blocked_field_never_reads_text[GuiButton-unsupported_control] PASSED [ 41%]
cli_anything/sap_gui/tests/test_core.py::test_wrong_session_never_looked_up PASSED [ 43%]
cli_anything/sap_gui/tests/test_core.py::test_missing_field PASSED       [ 45%]
cli_anything/sap_gui/tests/test_core.py::test_status_and_empty_text PASSED [ 47%]
cli_anything/sap_gui/tests/test_core.py::test_modal_does_not_read_background_status PASSED [ 49%]
cli_anything/sap_gui/tests/test_core.py::test_unexpected_error_is_private PASSED [ 50%]
cli_anything/sap_gui/tests/test_core.py::test_repl_reuses_commands PASSED [ 52%]
cli_anything/sap_gui/tests/test_core.py::test_json_repl_attaches_once PASSED [ 54%]
cli_anything/sap_gui/tests/test_core.py::test_json_repl_stops_on_invalid_input[{}] PASSED [ 56%]
cli_anything/sap_gui/tests/test_core.py::test_json_repl_stops_on_invalid_input[[]] PASSED [ 58%]
cli_anything/sap_gui/tests/test_core.py::test_json_repl_stops_on_invalid_input[invalid] PASSED [ 60%]
cli_anything/sap_gui/tests/test_core.py::test_json_repl_stops_on_invalid_input[["--help"]] PASSED [ 62%]
cli_anything/sap_gui/tests/test_core.py::test_json_repl_stops_on_invalid_input[["repl"]] PASSED [ 64%]
cli_anything/sap_gui/tests/test_core.py::test_missing_backend PASSED     [ 66%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_help[] PASSED [ 68%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_help[session list] PASSED [ 70%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_help[session info] PASSED [ 72%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_help[screen inspect] PASSED [ 74%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_help[field get] PASSED [ 76%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_help[status get] PASSED [ 78%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_usage_json PASSED [ 80%]
cli_anything/sap_gui/tests/test_full_e2e.py::TestCLISubprocess::test_json_stream_error PASSED [ 82%]
poc/test_probe.py::ProbeTests::test_busy_session PASSED                  [ 84%]
poc/test_probe.py::ProbeTests::test_com_error_omits_description PASSED   [ 86%]
poc/test_probe.py::ProbeTests::test_disabled_server PASSED               [ 88%]
poc/test_probe.py::ProbeTests::test_explicit_details PASSED              [ 90%]
poc/test_probe.py::ProbeTests::test_inventory_skips_metadata PASSED      [ 92%]
poc/test_probe.py::ProbeTests::test_limit PASSED                         [ 94%]
poc/test_probe.py::ProbeTests::test_metadata_is_redacted PASSED          [ 96%]
poc/test_probe.py::ProbeTests::test_missing_component PASSED             [ 98%]
poc/test_probe.py::ProbeTests::test_multiple_targets_require_selection PASSED [100%]

====================== 51 passed, 1 deselected in 6.16s =======================
```

</details>
