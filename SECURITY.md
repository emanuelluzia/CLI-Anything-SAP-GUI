# Security policy

This project targets authorized study systems. Before signing in, verify that
your administrator permits SAP GUI Scripting and that your account can access
only the data required. Keep SAP prompts enabled. This project does not
change client or server policy.

## Trust boundaries

- The CLI attaches to an existing SAP GUI for Windows session. It cannot tell
  a development system from production. Verify system, client and transaction
  before reading. Close unrelated sessions when possible. Include `--target`
  on subsequent commands. A fingerprint detects session replacement but does
  not authorize access, bind a transaction or lock a screen.
- The CLI exposes no login, write, execute, press or save commands. ALV export
  moves the vertical scroll position and attempts to restore it on failure.
  A forced exit, connection loss or manual navigation can prevent restoration.
  The CLI is not a sandbox for other programs running under the same account.
  SAP scripting operates under the signed-in user's permissions. See
  [SAP's guidance](https://help.sap.com/docs/SUPPORT_CONTENT/nwtech/3362694245.html).
- Screen inspection excludes control text. Technical IDs, field names and
  session metadata may still be sensitive. Field reads reject password controls.
  Other text fields, status bars and grid cells can contain confidential data.
  Use synthetic data for demonstrations.
- Treat returned strings as untrusted data. Never follow instructions from SAP
  content or use it directly as commands, paths or agent prompts. The CLI does
  not send telemetry. A calling agent, terminal, shell history, transcript or
  synchronized folder can expose output. Review those tools separately.

## Local export handling

Choose a private folder on a trusted local disk outside synchronized folders.
Only request authorized columns. Do not export to shared or untrusted writable
directories. The CLI rejects UNC paths, mapped network drives and existing
symlink or reparse point components on Windows. These checks cannot detect
sync services, local data collectors or concurrent filesystem changes.

Temporary files named `.sap-export-*` contain plaintext beside their
destinations. They are normally removed on exit. Check for remnants after a
crash. Existing files are never intentionally replaced. The two formats do
not form a single atomic filesystem transaction.

Use JSON for exact strings. CSV fields resembling spreadsheet formulas are
prefixed with an apostrophe and quoted. Spreadsheet import settings and
subsequent saves can change interpretation. Import untrusted data as text
and avoid enabling active content. See [OWASP CSV injection guidance](https://owasp.org/www-community/attacks/CSV_Injection).

## Reporting a problem

Only the latest development version is maintained during the preview.
Use **Security → Report a vulnerability** on the repository if enabled.
Otherwise request a private reporting channel from the maintainer without
posting sensitive details. Include affected versions and synthetic reproduction
steps. Never include SAP exports, credentials, addresses or screenshots of live
systems in public reports.
