# Proof-of-concept test plan

This historical record covers `poc/probe.py`. For the installed MVP, use
[the CLI test plan and results](cli_anything/sap_gui/tests/TEST.md).

The scope is read-only access from Python on Windows. No transaction navigation,
field values, button actions, saves or configuration changes are part of this test.

## Offline checks

Run `python -m unittest discover -s poc -p "test_*.py" -v` using Python 3.11.
Use synthetic COM objects to check session selection, disabled or busy targets,
redaction, traversal limits and lookup consistency. These tests provide no
evidence of a working SAP connection.

## Live checks

Use the interactive Windows desktop with one authenticated study session.
Keep the active window unchanged during the scan. Run `python poc/probe.py`
and `python poc/probe.py --inspect`. SAP may ask you to authorize attachment.

1. Confirm that a running SAP GUI exposes its COM object and scripting engine.
2. Check the connection and session counts and the server scripting flag.
3. Check that all three metadata presence flags are true.
4. Check the active window's node count, types, ID coverage and truncation flag.
5. Look up each distinct ID/type pair via `FindById(id, False)` and compare
   both properties on the returned component. Investigate mismatches before
   relying on a selector. A successful read alone does not prove uniqueness.

For negative conditions use doubles. Do not disable security settings, log out
or disturb another session to induce a failure.

## Results — 2026-12-20

Tested locally with Windows x64, SAP GUI for Windows 8.00, Python 3.11.9
x64, pip 24.0 and pywin32 312 in a project virtual environment. Git and
the Python launcher were available. The initial interpreter lacked pywin32,
Click, pytest and comtypes. Only pywin32 was needed for this probe.

| Check | Observed result |
| --- | --- |
| Isolated Windows context | SAP ROT wrapper instantiated, but no SAPGUI entry was visible. |
| Interactive desktop | SAP Logon was running. The SAPGUI entry was visible and the machine-level UserScripting value was 1. |
| PowerShell reflection | GetScriptingEngine returned [0x80029C4A](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-erref/705fb797-2175-4a90-b5a3-3918024b10b8) (type library or DLL loading error). Its underlying cause remains unresolved. A supplementary type library check raised AttributeError, so it did not establish a registration problem. |
| Python direct COM access | GetObject and GetScriptingEngine succeeded. One connection, one session, DisabledByServer false. The owner confirmed the study target. |
| Session.Info | SystemName, Client and Transaction were all nonempty. Values omitted. |
| ActiveWindow | 217 nodes, including the window, across 12 types. No truncation at the default cap of 500. |
| Reverse lookup | 217 distinct technical IDs. All 217 resolved to matching IDs and types using FindById. |
| Offline validation | 9 unittest cases passed. The help command worked and pip check found no broken dependencies. |

The window contained 177 GuiMenu items, 29 GuiButton controls, two
GuiToolbar objects and one each of GuiMainWindow, GuiMenubar, GuiOkCodeField,
GuiTitlebar, GuiUserArea, GuiLabel, GuiCTextField, GuiStatusbar and GuiStatusPane.

Both inventory and inspection ran against the actual desktop. No raw SAP
identifiers, user names, credentials or field values are recorded here.
The live probe used the summary mode. Detailed output was tested offline.

This is a snapshot of one window. No grid, classic table, modal dialog or
multi-session scenario was validated live. ID stability across navigation
is untested. Busy checks cannot guarantee a COM call will return promptly.
No write authorization, business operation or transaction launch was tested.
