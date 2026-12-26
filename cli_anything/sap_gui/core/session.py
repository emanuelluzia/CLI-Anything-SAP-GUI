"""Index selection and identity checks for existing sessions."""

import hashlib
from dataclasses import dataclass

from ..utils.sap_gui_backend import SapError


@dataclass(frozen=True)
class Selection:
    connection: int | None = None
    session: int | None = None
    target: str | None = None


def inventory(app):
    """Do not request system metadata from every open connection."""
    connections = app.Connections
    rows = []
    for i in range(connections.Count):
        connection = connections.ElementAt(i)
        disabled = bool(connection.DisabledByServer)
        row = {"connection": i, "disabled_by_server": disabled, "sessions": []}
        if not disabled:
            sessions = connection.Sessions
            row["sessions"] = [
                {"session": j, "busy": bool(sessions.ElementAt(j).Busy)}
                for j in range(sessions.Count)
            ]
        rows.append(row)
    return {"connections": rows}


def _select(collection, index, kind):
    count = collection.Count
    if not count:
        raise SapError(f"no_{kind}", f"No open {kind} found.")
    if index is None:
        if count != 1:
            raise SapError(f"ambiguous_{kind}", f"Choose --{kind} using session list.")
        index = 0
    if not 0 <= index < count:
        raise SapError(f"invalid_{kind}", f"Check --{kind} using session list.")
    return index, collection.ElementAt(index)


def select_session(app, selection):
    i, connection = _select(app.Connections, selection.connection, "connection")
    if connection.DisabledByServer:
        raise SapError("scripting_disabled", "Server scripting is disabled.")
    j, session = _select(connection.Sessions, selection.session, "session")
    if session.Busy:
        raise SapError("busy", "Wait for SAP to finish the current request.")
    info = session.Info
    if not info.User or not info.SystemSessionId:
        raise SapError("not_authenticated", "Sign in manually to the study system.")

    # SAP shares SystemSessionId among modes of one connection.
    identity = (info.SystemName, info.Client, info.SystemSessionId, str(info.SessionNumber))
    target = hashlib.sha256("\0".join(identity).encode()).hexdigest()[:24]
    if selection.target is not None and selection.target != target:
        raise SapError("stale_target", "Session changed. Verify session info again.")
    metadata = {"connection": i, "session": j, "target": target,
                "system": identity[0], "client": identity[1], "transaction": info.Transaction}
    return session, metadata
