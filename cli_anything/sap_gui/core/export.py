"""Export a single ALV scan to one or both local formats."""

import csv
import json
import ntpath
import os
import stat
import unicodedata
from contextlib import ExitStack, contextmanager
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

from .screen import lookup, table_kind
from .table import _columns, _viewport
from ..utils.sap_gui_backend import SapError


def _scan(session, grid, available, selected, total, original, write):
    """Read absolute indices exactly once, including a clamped final page."""
    cursor = pages = 0
    window = session.ActiveWindow.Id
    height = grid.VisibleRowCount if total else 0
    if total and height <= 0:
        raise SapError("invalid_view", "Make the ALV grid visible before exporting.")
    moved = False
    try:
        while cursor < total:
            if session.ActiveWindow.Id != window:
                raise SapError("changed_view", "The active window changed during export.")
            requested = min(cursor, max(0, total - height))
            if grid.FirstVisibleRow != requested:
                moved = True
                grid.FirstVisibleRow = requested
            count, first, visible = _viewport(grid, "alv")
            if count != total or not first <= cursor < first + visible:
                raise SapError("page_unavailable", "SAP did not display the requested rows.")
            if _columns(grid, "alv") != available:
                raise SapError("changed_view", "The ALV layout changed during export.")
            end = first + visible
            for index in range(cursor, end):
                values = {key: grid.GetCellValue(index, key) for key in selected}
                if not all(isinstance(value, str) for value in values.values()):
                    raise SapError("invalid_cell", "An ALV cell did not return text.")
                write(values)
            if (_viewport(grid, "alv") != (total, first, visible)
                    or _columns(grid, "alv") != available or session.ActiveWindow.Id != window):
                raise SapError("changed_view", "The ALV view changed during export.")
            pages += 1
            cursor = end
    finally:
        if moved:
            try:
                grid.FirstVisibleRow = original
                if grid.FirstVisibleRow != original:
                    raise ValueError
            except Exception:
                raise SapError("restore_failed", "Check the ALV scroll position manually.") from None
    if total and grid.FirstVisibleRow != original:
        raise SapError("restore_failed", "The original scroll position could not be verified.")
    return pages


def _csv_text(text):
    # Quoting alone does not keep a spreadsheet from evaluating a formula.
    probe = unicodedata.normalize("NFKC", text).lstrip().lstrip("\ufeff").lstrip()
    if probe.startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def local_output(name):
    """Reject non-local destinations before any filesystem probe or SAP read."""
    invalid = SapError("invalid_output", "Use a regular file on a private local drive.")
    raw = os.fspath(name)
    win = PureWindowsPath(raw)
    reserved = ntpath.isreserved(raw) if hasattr(ntpath, "isreserved") else win.is_reserved()
    if (raw.replace("\\", "/").startswith("//") or "\x00" in raw
            or ":" in raw[len(win.drive):] or reserved
            or (win.drive and not win.root)):
        raise invalid
    path = Path(os.path.abspath(raw))
    if os.name == "nt":
        import ctypes

        # Refuse UNC working directories and mapped drives as well.
        if (path.drive.startswith("\\") or
                ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 6)):
            raise invalid
    # Walk from the root so a junction cannot redirect later checks to a share.
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            break
        except OSError:
            raise invalid from None
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise invalid
    return path


@contextmanager
def _outputs(paths, columns):
    """Stage data beside each destination. Never replace an existing export."""
    staged = {}
    try:
        with ExitStack() as stack:
            for path in paths:
                if path.exists():
                    raise SapError("output_exists", "Choose a new output filename.")
                path.parent.mkdir(parents=True, exist_ok=True)
                encoding = "utf-8-sig" if path.suffix.lower() == ".csv" else "utf-8"
                handle = stack.enter_context(NamedTemporaryFile(
                    mode="w", encoding=encoding, newline="", dir=path.parent,
                    prefix=".sap-export-", delete=False))
                staged[path] = handle
            by_format = {path.suffix.lower(): handle for path, handle in staged.items()}
            json_file = by_format.get(".json")
            csv_writer = None
            if csv_file := by_format.get(".csv"):
                csv_writer = csv.writer(csv_file, quoting=csv.QUOTE_ALL)
                csv_writer.writerow(map(_csv_text, columns))
            if json_file:
                json_file.write("[")
            first = True

            def write(values):
                nonlocal first
                if json_file:
                    json_file.write("\n  " if first else ",\n  ")
                    json.dump(values, json_file, ensure_ascii=False)
                if csv_writer:
                    csv_writer.writerow(_csv_text(values[key]) for key in columns)
                first = False

            yield write
            if json_file:
                json_file.write("\n]\n")

        # Windows rename refuses existing destinations. POSIX rename replaces
        # them, so use an exclusive hard link on that platform instead.
        published = []
        try:
            for path, handle in staged.items():
                source = Path(handle.name)
                identity = source.stat()
                if os.name == "nt":
                    source.rename(path)
                else:
                    os.link(source, path)
                published.append((path, identity))
        except BaseException:
            for path, identity in published:
                if path.exists() and os.path.samestat(identity, path.stat()):
                    path.unlink()
            raise
    finally:
        for handle in staged.values():
            Path(handle.name).unlink(missing_ok=True)


def export_grid(session, technical_id, columns, outputs):
    paths = [local_output(name) for name in outputs]
    formats = {path.suffix.lower() for path in paths}
    if not paths or len(formats) != len(paths) or not formats <= {".json", ".csv"}:
        raise SapError("invalid_output", "Specify one .json and/or one .csv output.")
    grid = lookup(session, technical_id)
    if table_kind(grid, grid.Type) != "alv":
        raise SapError("unsupported_control", "Automatic pagination requires an ALV grid.")
    total, original, _ = _viewport(grid, "alv")
    available = _columns(grid, "alv")
    selected = list(columns) or available
    if (not selected or len(set(available)) != len(available)
            or len(set(selected)) != len(selected)
            or any(key not in available for key in selected)):
        raise SapError("invalid_column", "Select distinct ALV column IDs from --metadata-only.")
    try:
        with _outputs(paths, selected) as write:
            pages = _scan(session, grid, available, selected, total, original, write)
    except FileExistsError:
        raise SapError("output_exists", "Choose a new output filename.") from None
    except OSError:
        raise SapError("output_error", "Check the local path, permissions and disk space.") from None
    return {"rows_exported": total, "columns_exported": len(selected), "pages": pages,
            "position_restored": True, "files": [str(name) for name in outputs]}
