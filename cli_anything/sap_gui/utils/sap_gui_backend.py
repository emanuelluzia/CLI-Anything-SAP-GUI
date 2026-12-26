"""Only attach to a running SAP GUI. Never open a connection."""

from contextlib import contextmanager


class SapError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class Backend:
    """Keep one application per CLI process. Reacquire individual controls on each read."""

    def __init__(self):
        self._running = None
        self._app = None

    def _attach(self, com_error):
        import win32com.client

        try:
            self._running = win32com.client.GetObject("SAPGUI")
        except (com_error, OSError):
            raise SapError("gui_unavailable", "Check SAP Logon on this Windows desktop.") from None
        try:
            return self._running.GetScriptingEngine
        except (com_error, AttributeError):
            raise SapError("scripting_unavailable", "Check SAP GUI Scripting and prompts.") from None

    @contextmanager
    def application(self):
        try:
            import pywintypes

            if self._app is None:
                self._app = self._attach(pywintypes.com_error)
        except ImportError:
            raise SapError("backend_missing", "Use Windows with pywin32 installed.") from None

        try:
            yield self._app
        except pywintypes.com_error as exc:
            # COM descriptions can contain private business data.
            if exc.excepinfo and exc.excepinfo[5] == 624:
                raise SapError("scripting_disabled", "Server scripting is disabled.") from None
            raise SapError("com_error", "SAP read failed. Check the session and retry.") from None
        except AttributeError:
            raise SapError("property_unavailable", "SAP did not expose a required property.") from None
