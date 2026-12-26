"""Read controls belonging to the selected session's active window."""

from ..utils.sap_gui_backend import SapError

TEXT_FIELDS = {"GuiTextField", "GuiCTextField", "GuiOkCodeField"}


def table_kind(node, kind):
    if kind == "GuiTableControl":
        return "classic"
    if kind == "GuiGridView" or (kind == "GuiShell" and node.SubType == "GridView"):
        return "alv"
    return None


def inspect(session, limit):
    window = session.ActiveWindow
    components = []

    def walk(node, parent):
        technical_id, kind = node.Id, node.Type
        container = bool(node.ContainerType)
        entry = {"id": technical_id, "parent": parent, "type": kind,
                 "container": container, "readable_field": kind in TEXT_FIELDS}
        if family := table_kind(node, kind):
            entry["table_kind"] = family
        if kind in TEXT_FIELDS:
            entry["name"] = node.Name
            entry["changeable"] = bool(node.Changeable)
        components.append(entry)
        if container:
            children = node.Children
            for index in range(children.Count):
                if len(components) >= limit or not walk(children.ElementAt(index), technical_id):
                    return False
        return True

    complete = walk(window, None)
    return {"window": window.Id, "count": len(components), "truncated": not complete,
            "components": components}


def lookup(session, technical_id):
    window_id = session.ActiveWindow.Id
    # Accept both a full SAP ID and a session-relative wnd[N]/... path.
    if technical_id.startswith("wnd["):
        technical_id = f"{session.Id}/{technical_id}"
    if not technical_id.startswith(window_id + "/"):
        raise SapError("wrong_window", "Use an ID from the current screen inspect.")
    control = session.FindById(technical_id, False)
    if control is None or control.Id != technical_id:
        raise SapError("control_not_found", "Inspect the current screen again.")
    return control


def field(session, technical_id):
    control = lookup(session, technical_id)
    kind = control.Type
    if kind == "GuiPasswordField":
        raise SapError("protected_field", "Password fields cannot be read.")
    if kind not in TEXT_FIELDS:
        raise SapError("unsupported_control", "Choose a readable text field.")
    return {"id": control.Id, "type": kind, "value": control.Text}


def status(session):
    if session.ActiveWindow.Type != "GuiMainWindow":
        raise SapError("modal_window", "The main window is not active.")
    bar = lookup(session, "wnd[0]/sbar")
    if bar.Type != "GuiStatusbar":
        raise SapError("unsupported_control", "Expected a SAP status bar.")
    return {"id": bar.Id, "text": bar.Text, "message_type": bar.MessageType,
            "message_id": bar.MessageId, "message_number": bar.MessageNumber}
