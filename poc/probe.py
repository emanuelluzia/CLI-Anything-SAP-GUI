"""Read-only SAP GUI Scripting probe. Never opens a connection or sends input."""

import argparse
import json
from collections import Counter


def inspect_window(session, limit, details):
    types = Counter()
    components = []
    complete_ids = 0
    targets = set()

    def walk(node):
        nonlocal complete_ids
        kind, technical_id = node.Type, node.Id
        types[kind] += 1
        complete_ids += bool(technical_id)
        if technical_id:
            targets.add((technical_id, kind))
        container = bool(node.ContainerType)
        if details:
            components.append({"id": technical_id, "type": kind, "container": container})
        if container:
            children = node.Children
            for index in range(children.Count):
                if types.total() >= limit or not walk(children.ElementAt(index)):
                    return False
        return True

    complete = walk(session.ActiveWindow)
    matched = 0
    for technical_id, kind in targets:
        found = session.FindById(technical_id, False)
        if found is not None and found.Id == technical_id and found.Type == kind:
            matched += 1
    screen = {"nodes": types.total(), "with_id": complete_ids,
              "distinct_ids": len({item[0] for item in targets}),
              "resolved_id_type_pairs": matched,
              "types": dict(types), "truncated": not complete}
    if details:
        screen["components"] = components
    return screen


def probe(args):
    result = {"stage": "import", "status": "error"}
    try:
        import win32com.client

        result["stage"] = "rot"
        sap = win32com.client.GetObject("SAPGUI")
        result["stage"] = "engine"
        app = sap.GetScriptingEngine
        result["stage"] = "connections"
        connections = app.Connections
        count = connections.Count
        result["connections"] = count
        if not count:
            return dict(result, status="no_connection")
        if args.connection is None and count != 1:
            return dict(result, status="select_connection")
        index = args.connection or 0
        if not 0 <= index < count:
            return dict(result, status="invalid_connection")
        result["connection_index"] = index
        connection = connections.ElementAt(index)
        result["disabled_by_server"] = bool(connection.DisabledByServer)
        if result["disabled_by_server"]:
            return dict(result, status="disabled_by_server")
        result["stage"] = "sessions"
        sessions = connection.Sessions
        count = sessions.Count
        result["sessions"] = count
        if not count:
            return dict(result, status="no_session")
        if not args.inspect:
            return dict(result, status="ok")
        if args.session is None and count != 1:
            return dict(result, status="select_session")
        index = args.session or 0
        if not 0 <= index < count:
            return dict(result, status="invalid_session")
        result["session_index"] = index
        session = sessions.ElementAt(index)
        if session.Busy:
            return dict(result, status="busy")
        result["stage"] = "info"
        info = session.Info
        fields = {"system": info.SystemName, "client": info.Client,
                  "transaction": info.Transaction}
        result["present"] = {name: bool(value) for name, value in fields.items()}
        if args.details:
            result["info"] = fields
        result["stage"] = "screen"
        result["screen"] = inspect_window(session, args.limit, args.details)
        return dict(result, status="ok")
    except Exception as exc:
        # COM descriptions can contain private SAP data.
        result["error"] = type(exc).__name__
        if hasattr(exc, "hresult"):
            result["hresult"] = f"0x{exc.hresult & 0xffffffff:08X}"
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connection", type=int, help="Zero-based study connection index")
    parser.add_argument("--session", type=int, help="Zero-based study session index")
    parser.add_argument("--inspect", action="store_true",
                        help="Read session metadata and enumerate the active window")
    parser.add_argument("--limit", type=int, default=500,
                        help="Maximum number of screen nodes (default 500)")
    parser.add_argument("--details", action="store_true",
                        help="Include private SAP identifiers and session values in local stdout")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    if (args.details or args.session is not None) and not args.inspect:
        parser.error("--details and --session require --inspect")
    result = probe(args)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
