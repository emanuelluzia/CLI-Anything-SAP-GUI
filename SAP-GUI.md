# SAP GUI harness architecture

Version 0.3.1 implements the read core in `cli_anything/sap_gui/`.
The original diagnostic in `poc/` remains independent of the installed CLI.

## Integration boundary

An agent invokes a local Click command. A Python adapter attaches through
`win32com.client.GetObject("SAPGUI")` and reads `GetScriptingEngine`.
SAP GUI remains responsible for its authenticated session and communicates
with the application server. No RFC, ADT, database, screenshots or simulated
mouse actions are needed for the tested path.

The [ArcGIS Pro project](https://github.com/Jasper0122/CLI-Anything-Arcgis-Pro)
uses an in-process add-in for live access. Its separation of domain commands
from proprietary APIs is useful here. SAP already exposes a running scripting
object, so the adapter stays in the CLI process.

Relevant SAP contracts are [GuiApplication](https://help.sap.com/docs/help/b47d018c3b9b45e897faf66a6c0885a8/a020c8f8cfaf48ec9b579d5961889639.html),
[GuiSession](https://help.sap.com/docs/sap_gui_for_windows/b47d018c3b9b45e897faf66a6c0885a8/a4e022f6c155414d9c8ae8eba422cac5.html)
and [GuiComponent](https://help.sap.com/docs/sap_gui_for_windows/b47d018c3b9b45e897faf66a6c0885a8/8ba9356d3c524ee2b3ded3f97b0a86ba.html).

## Implemented read path

The standalone project root is the harness root. The pip package uses a
PEP 420 namespace, a Click console entry point, an equivalent module entry
point and a packaged agent skill. See [CLI-Anything](https://github.com/HKUDS/CLI-Anything),
[HARNESS](https://github.com/HKUDS/CLI-Anything/blob/main/cli-anything-plugin/HARNESS.md)
and the [Codex skill](https://github.com/HKUDS/CLI-Anything/tree/main/codex-skill).

1. `sap_gui_cli.py` routes the same seven Click commands in one-shot, interactive
   and line-oriented JSON modes. The interactive shell uses upstream ReplSkin
   with no file history. The JSON stream exits on the first error.
2. `utils/sap_gui_backend.py` lazily acquires and retains one GUI application
   per invocation. Reusing the REPL avoids repeated attachments. Separate
   processes and SAP policies can still cause additional prompts. No server
   or client security settings are changed.
3. `core/session.py` lists indices and busy flags. Targeted commands reacquire
   a session and check authentication. An optional fingerprint compares
   system, client, SystemSessionId and SessionNumber without printing the raw
   server session ID. It detects replacement, not authorization or navigation.
   The operator must identify the study system. No local session file exists.
4. `core/screen.py` walks ActiveWindow.Children with a node limit, resolves
   IDs in the selected window and checks returned IDs and control types
   before reading Text. Screen discovery never requests cell values.
5. `core/table.py` supports [ALV grids](https://help.sap.com/docs/help/b47d018c3b9b45e897faf66a6c0885a8/4af24c3281fb4d6a809e53238562d3b2.html)
   via ColumnOrder and GetCellValue using absolute row positions. For
   [classic table controls](https://help.sap.com/doc/9215986e54174174854b0af6bb14305a/800.08/en-US/sap_gui_scripting_api.pdf#page=235)
   GetCell uses viewport-relative rows and numeric columns. The reader
   compares the viewport and column keys before and after a data read.
   It does not detect every change to content within the same layout.
6. `core/export.py` moves only the ALV FirstVisibleRow property. It reads
   absolute row indices in order, skipping any overlap on the last page.
   Page checks detect a changed viewport, window, row count or column order.
   A finally block restores the starting row even on read errors. Both
   output streams are staged beside their destinations, then published
   without overwriting an existing file. Session identifiers and local
   control IDs are excluded from exported rows.

## Limitations and future work

COM calls are synchronous. The integration harness sets a watchdog, but the
CLI itself cannot interrupt a pending SAP approval or guarantee an atomic
screen snapshot. Re-inspect after navigation. Rendering previews, classic table scrolling,
transaction execution, button presses and field changes remain outside
the read core. Any future mutation needs a separate authorization and
confirmation design. SAP commits cannot be reversed via local CLI history.

## Distribution

The [standalone contribution rules](https://github.com/HKUDS/CLI-Anything/blob/main/CONTRIBUTING.md)
allow a registry-only PR after publication via pip or a Git URL. Check the
current registry schema and name availability at release time. Supply
`name`, `display_name`, `version`, `description`, `requires`, `homepage`
(SAP product page), `source_url`, `install_cmd`, `entry_point`, `skill_md`
(raw public skill URL), `category` and `contributors`. Publication, issues
and pull requests require owner approval.
