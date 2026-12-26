# Changelog

## 0.3.1 — first public preview

- Restrict export destinations to regular local paths and check Windows drive
  types and redirecting filesystem entries before accessing SAP.
- Protect CSV fields and headers with formula-like prefixes, including
  full-width characters. Escape terminal control characters in human output.
- Keep invalid command arguments out of usage errors.
- Add source and wheel checks, a Windows CI workflow and security guidelines.

## 0.3.0 — local preview

- Export filtered ALV results to CSV and JSON in a single pass. Restore the
  starting vertical position and refuse existing output files.

## 0.2.0 — local preview

- Discover ALV and classic table controls, inspect columns and read bounded
  sets of visible rows.

## 0.1.0 — local preview

- Discover sessions, inspect controls, read text fields and status messages,
  and reuse an attachment in an interactive or JSON REPL.
