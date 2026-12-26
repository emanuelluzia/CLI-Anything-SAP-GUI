# SAP GUI read core

Install the standalone project with `python -m pip install .` on Windows
with Python 3.11+ and an authenticated SAP GUI for Windows study session.
Run `cli-anything-sap-gui --help` or `python -m cli_anything.sap_gui --help`.

Use [the packaged skill](skills/SKILL.md) for session selection, JSON examples,
control discovery and safety boundaries. Use `table read ID --metadata-only`
before reading visible rows from a supported table. To export the entire
authorized ALV result, run `table export ID -o exports/data.json -o exports/data.csv`
in the REPL. The command scrolls vertically and restores the starting position.
The default REPL uses the unmodified
[CLI-Anything ReplSkin](https://github.com/HKUDS/CLI-Anything/blob/main/cli-anything-plugin/repl_skin.py)
under its [Apache 2.0 license](utils/LICENSE-CLI-Anything.txt).
