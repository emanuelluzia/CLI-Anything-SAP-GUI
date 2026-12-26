"""Bounded reads of the current viewport. No scrolling or selection changes."""

from .screen import TEXT_FIELDS, lookup, table_kind
from ..utils.sap_gui_backend import SapError

MAX_ROWS = 100
MAX_COLUMNS = 20


def _viewport(control, family):
    total = control.RowCount
    if not total:
        return 0, 0, 0
    first = (control.FirstVisibleRow if family == "alv"
             else control.VerticalScrollbar.Position)
    if first < 0 or first >= total:
        raise SapError("invalid_view", "Inspect the table again after it finishes loading.")
    return total, first, min(control.VisibleRowCount, total - first)


def _columns(control, family):
    if family == "classic":
        return [str(i) for i in range(control.Columns.Count)]
    order = control.ColumnOrder
    return [order.ElementAt(i) for i in range(order.Count)]


def _classic_value(cell):
    kind = cell.Type
    if kind in TEXT_FIELDS or kind in {"GuiLabel", "GuiComboBox"}:
        return cell.Text, None
    if kind in {"GuiCheckBox", "GuiRadioButton"}:
        return bool(cell.Selected), None
    if kind == "GuiPasswordField":
        return None, "protected_field"
    return None, "unsupported_control"


def read(session, technical_id, offset, limit, columns, metadata_only):
    window_id = session.ActiveWindow.Id
    control = lookup(session, technical_id)
    family = table_kind(control, control.Type)
    if not family:
        raise SapError("unsupported_control", "Choose a table identified by screen inspect.")
    if not 1 <= limit <= MAX_ROWS or offset < 0 or len(columns) > MAX_COLUMNS:
        raise SapError("invalid_range", "Check table row and column limits.")
    total, first, visible = _viewport(control, family)
    available = _columns(control, family)
    if len(set(columns)) != len(columns) or any(key not in available for key in columns):
        raise SapError("invalid_column", "Choose distinct column IDs from --metadata-only.")
    result = {"id": control.Id, "table_kind": family, "row_count": total,
              "first_visible_row": first, "visible_row_count": visible,
              "column_count": len(available), "metadata_only": metadata_only}
    if metadata_only:
        return {**result, "columns": available}

    selected = list(columns) if columns else available[:MAX_COLUMNS]
    if not selected and visible:
        raise SapError("no_columns", "No columns available on this table.")
    rows, skipped = [], []
    for local_row in range(offset, min(offset + limit, visible)):
        absolute = first + local_row
        values = {}
        for key in selected:
            if family == "alv":
                values[key] = control.GetCellValue(absolute, key)
            else:
                cell = control.GetCell(local_row, int(key))
                values[key], reason = _classic_value(cell)
                if reason:
                    skipped.append({"row": absolute, "column": key, "reason": reason})
        rows.append({"index": absolute, "values": values})

    # Discard the snapshot if the user moved the viewport during COM reads.
    if (_viewport(control, family) != (total, first, visible)
            or _columns(control, family) != available or session.ActiveWindow.Id != window_id):
        raise SapError("changed_view", "The table changed during the read. Inspect it again.")
    return {**result, "columns": selected, "rows": rows, "skipped": skipped,
            "rows_truncated": len(rows) < total,
            "columns_truncated": len(selected) < len(available)}
