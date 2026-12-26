# Contributing

Contributions should improve read-only inspection or reliability in authorized
SAP GUI for Windows sessions. Discuss changes to the supported operations,
session model or JSON contract before implementing them. See [SECURITY.md](SECURITY.md)
for private reporting and [SAP-GUI.md](SAP-GUI.md) for architecture.

## Develop and test

From a checkout, use Python 3.11 or later. In PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
$env:CLI_ANYTHING_FORCE_INSTALLED = '1'
python -m pytest -m "not live" -q
```

Use synthetic objects for errors and edge cases. The offline suite must work
without SAP. Keep live tests opt-in, in one attached process where possible.
Follow the [test plan](cli_anything/sap_gui/tests/TEST.md) only with explicit
permission and an isolated study session. Never commit raw outputs or system
identifiers. Keep both SKILL.md files identical. Preserve the unmodified
upstream REPL skin and its license.

## Package checks

In a fresh checkout with an empty dist directory, install `build` and `twine`
in the development environment. Run:

```powershell
python -m build
python -m twine check --strict dist/*
python tools/check_release.py
```

The package check compares the wheel against reviewed source files and
checks the source archive against an allowlist. Update the allowlist only
after reviewing each new file. Run the installed executable outside the
source directory before a release.

## Pull requests

Describe user-visible behavior and test evidence. Use conventional commits
such as `fix: reject stale session selection`. Mark anything not tested live.
No public submission should contain real SAP records. The GitHub workflow
checks Windows builds and offline tests only. It has no release or publishing job.
