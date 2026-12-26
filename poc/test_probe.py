"""Offline checks only. Never attach to the user's real SAP session."""

import json
import sys
import unittest
from types import SimpleNamespace as Data
from unittest.mock import Mock, patch

from probe import probe


class Collection:
    def __init__(self, *items):
        self.Count = len(items)
        self.ElementAt = items.__getitem__


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.args = Data(connection=None, session=None, inspect=True, details=False, limit=5)
        self.field = Data(Type="GuiTextField", Id="private-id", ContainerType=False)
        window = Data(Type="GuiMainWindow", Id="wnd[0]", ContainerType=True,
                      Children=Collection(self.field))
        self.session = Data(Busy=False, ActiveWindow=window,
                            Info=Data(SystemName="private-system", Client="001",
                                      Transaction="private-transaction"),
                            FindById=Mock(side_effect=lambda key, _: {
                                window.Id: window, self.field.Id: self.field}.get(key)))
        self.connection = Data(DisabledByServer=False, Sessions=Collection(self.session))
        self.app = Data(Connections=Collection(self.connection))
        self.client = Mock()
        self.client.GetObject.return_value = Data(GetScriptingEngine=self.app)
        modules = {"win32com": Data(client=self.client), "win32com.client": self.client}
        self.enterContext(patch.dict(sys.modules, modules))

    def test_metadata_is_redacted(self):
        result = probe(self.args)
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("private-", json.dumps(result))
        self.assertTrue(all(result["present"].values()))
        self.assertEqual(result["screen"]["resolved_id_type_pairs"], 2)
        self.assertFalse(result["screen"]["truncated"])

    def test_explicit_details(self):
        self.args.details = True
        result = probe(self.args)
        self.assertEqual(result["info"]["client"], "001")
        self.assertEqual(result["screen"]["components"][1]["id"], self.field.Id)

    def test_limit(self):
        self.args.limit = 1
        screen = probe(self.args)["screen"]
        self.assertTrue(screen["truncated"])
        self.assertEqual(screen["nodes"], 1)
        self.session.FindById.assert_called_once_with("wnd[0]", False)

    def test_missing_component(self):
        self.session.FindById.side_effect = None
        self.session.FindById.return_value = None
        self.assertEqual(probe(self.args)["screen"]["resolved_id_type_pairs"], 0)

    def test_multiple_targets_require_selection(self):
        self.app.Connections = Collection(Data(), self.connection)
        self.assertEqual(probe(self.args)["status"], "select_connection")
        self.args.connection = 1
        self.connection.Sessions = Collection(Data(), self.session)
        self.assertEqual(probe(self.args)["status"], "select_session")
        self.args.session = -1
        self.assertEqual(probe(self.args)["status"], "invalid_session")
        self.args.session = 1
        self.assertEqual(probe(self.args)["status"], "ok")

    def test_disabled_server(self):
        self.connection.DisabledByServer = True
        del self.connection.Sessions
        self.assertEqual(probe(self.args)["status"], "disabled_by_server")

    def test_busy_session(self):
        self.session.Busy = True
        del self.session.Info
        self.assertEqual(probe(self.args)["status"], "busy")

    def test_inventory_skips_metadata(self):
        self.args.inspect = False
        del self.session.Info
        result = probe(self.args)
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("present", result)
        self.session.FindById.assert_not_called()

    def test_com_error_omits_description(self):
        self.client.GetObject.side_effect = RuntimeError("private-description")
        result = probe(self.args)
        self.assertEqual(result["stage"], "rot")
        self.assertEqual(result["status"], "error")
        self.assertNotIn("private-", json.dumps(result))
