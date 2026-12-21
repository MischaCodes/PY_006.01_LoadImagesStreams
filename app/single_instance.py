"""Nur eine Instanz je App (und Datenordner): ein zweiter Start holt die laufende nach vorn.

Technik: ein benannter lokaler Server (``QLocalServer``). Der erste Start lauscht darauf;
jeder weitere verbindet sich, schickt „aktivieren“ und beendet sich. Stürzt eine Instanz ab,
räumt ``removeServer`` den verwaisten Eintrag beim nächsten Start weg (die Verbindung
scheitert dann). Der Name enthält ein Kürzel des Datenordners (``MWG_DATASPACE``), damit
Tests und Rauchtests mit eigenem Datenordner nie an der echten, laufenden App scheitern.
``MWG_ALLOW_MULTIPLE=1`` schaltet die Sperre ab. Projektunabhängig – dieselbe Datei liegt
in jedem Projekt unter ``app/single_instance.py``.

Einbau in ``main()``, nach dem Anlegen der ``QApplication``::

    guard = SingleInstance(app.applicationName())
    if not guard.claim():
        return 0              # die laufende Instanz ist aktiviert
    ...
    window.show()
    guard.set_window(window)
"""

from __future__ import annotations

import getpass
import hashlib
import os

from PySide6.QtCore import QObject, Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QWidget

ENV_ALLOW_MULTIPLE = "MWG_ALLOW_MULTIPLE"
_MESSAGE = b"activate"
_CONNECT_MS = 500


def server_name(app_name: str) -> str:
    """Name des lokalen Servers: App, Benutzer und Datenordner-Kürzel."""
    scope = os.environ.get("MWG_DATASPACE", "")
    digest = hashlib.sha1(scope.encode("utf-8"), usedforsecurity=False).hexdigest()[:8]
    return f"mwg-{app_name}-{getpass.getuser()}-{digest}"


class SingleInstance(QObject):
    """Sperre je App. ``claim()`` liefert ``False``, wenn schon eine Instanz läuft."""

    def __init__(self, app_name: str) -> None:
        super().__init__()
        self._name = server_name(app_name)
        self._server: QLocalServer | None = None
        self._window: QWidget | None = None

    def claim(self) -> bool:
        """``True`` = diese Instanz ist die erste (oder die Sperre ist abgeschaltet);
        ``False`` = eine laufende Instanz wurde benachrichtigt, der Aufrufer beendet sich."""
        if os.environ.get(ENV_ALLOW_MULTIPLE):
            return True
        if self._notify_running():
            return False
        QLocalServer.removeServer(self._name)  # verwaisten Eintrag eines Absturzes
        server = QLocalServer(self)
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not server.listen(self._name):
            return True  # Sperre nicht möglich – lieber starten als gar nicht
        server.newConnection.connect(self._on_connection)
        self._server = server
        return True

    def set_window(self, window: QWidget) -> None:
        """Das Fenster, das ein zweiter Start nach vorn holen soll."""
        self._window = window

    def _notify_running(self) -> bool:
        socket = QLocalSocket(self)
        socket.connectToServer(self._name)
        if not socket.waitForConnected(_CONNECT_MS):
            return False
        socket.write(_MESSAGE)
        socket.waitForBytesWritten(_CONNECT_MS)
        socket.disconnectFromServer()
        return True

    def _on_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is not None:
                socket.deleteLater()
        self.activate_window()

    def activate_window(self) -> None:
        """Fenster aus Minimierung/Hintergrund holen."""
        window = self._window
        if window is None:
            return
        state = window.windowState() & ~Qt.WindowState.WindowMinimized
        window.setWindowState(state | Qt.WindowState.WindowActive)
        window.show()
        window.raise_()
        window.activateWindow()
