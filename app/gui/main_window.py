"""Hauptfenster: Navigationsleiste links, Screen-Stack rechts, Statusleiste am Fuss.
Dunkelmodus und "Eingaben zuruecksetzen" sitzen im Screen "Einstellungen"
(letzter Eintrag der Navigationsleiste) - eine Toolbar gibt es nicht.

_SCREENS beschreibt Icon, Beschriftung und Screen-Klasse; die Reihenfolge
bestimmt Navigationsleiste und QStackedWidget gleichermassen.

Das Hauptfenster oeffnet die Datenbank (``self.repo``, app/db/) und reicht sie an
die Screens weiter. Die Screens werden lose per Duck-Typing angesprochen -
implementiert ein Screen eine der Methoden, wird sie aufgerufen, sonst nicht:
    attach_repo(repo)   einmal nach dem Aufbau (Datenbank)
    reload()            beim Wechsel auf den Screen (Daten neu laden)
    retheme()           nach einem Hell/Dunkel-Wechsel (selbst gezeichnete Teile)
    persist_settings()  beim Schliessen (Eingaben nach state.ini)
    _restore_settings() nach "Eingaben zuruecksetzen"
    shutdown()          beim Schliessen (laufende Suche/Downloads abbrechen)
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import cast

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QStatusBar,
    QWidget,
)

from app.config import SNACKBAR_TIMEOUT_MS
from app.db.database import connect
from app.db.repository import Repository
from app.gui.screens.history_screen import HistoryScreen
from app.gui.screens.load_screen import LoadScreen
from app.gui.screens.settings_screen import SettingsScreen
from app.gui.themes import apply_theme
from app.gui.themes.tokens import palette
from app.gui.widgets.common import icon, set_main_window
from app.gui.widgets.quit_confirm import confirm_quit
from app.gui.widgets.startup_splash import screen_step
from app.settings import settings

_SCREENS = [
    ("cloud-download-outline", "Laden", LoadScreen),
    ("history", "Verlauf", HistoryScreen),
    ("cog-outline", "Einstellungen", SettingsScreen),  # immer als letzter Eintrag
]
_STATE = "state.window"


class MainWindow(QMainWindow):
    """Hauptfenster: Navigationsleiste, Screen-Stack, Statuszeile (siehe Modul-Docstring)."""

    def __init__(
        self,
        on_step: Callable[[str], None] | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> None:
        """Oeffnet die Datenbank (Tests uebergeben ``conn``), baut Navigationsleiste,
        Screen-Stack und Statuszeile auf, stellt Theme und Fenstergroesse wieder her.
        ``on_step`` erfaehrt, was gerade geladen wird (Startfenster)."""
        super().__init__()
        step = on_step or (lambda _text: None)
        self.setWindowTitle("LoadImagesStreams")
        self.setWindowIcon(icon("cloud-download-outline", palette(dark=False).accent))
        self.dark_mode = False
        step("Datenbank wird geöffnet …")
        self.repo = Repository(conn if conn is not None else connect())

        self.nav_rail = QListWidget()
        self.nav_rail.setObjectName("navRail")
        self.nav_rail.setIconSize(QSize(28, 28))
        # 80px, nicht 64: bei 64 überragt die QSS-Box (Icon + Innenabstand +
        # Rand) die Liste um ~12px – das Item wird dann rechts abgeschnitten.
        self.nav_rail.setFixedWidth(80)
        self.nav_rail.setFlow(QListWidget.Flow.TopToBottom)
        self.nav_rail.setMovement(QListWidget.Movement.Static)
        self.nav_rail.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.nav_rail.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.stack = QStackedWidget()
        for icon_name, label, screen_cls in _SCREENS:
            # nur das Icon anzeigen (Platz sparen) - die Beschriftung kommt als
            # Tooltip, den Qt beim Verlassen des Icons bzw. beim Klick von
            # selbst wieder ausblendet.
            item = QListWidgetItem(icon(icon_name), "")
            item.setToolTip(label.replace("\n", " "))
            self.nav_rail.addItem(item)
            step(screen_step(label))
            screen = screen_cls()
            attach = getattr(screen, "attach_repo", None)
            if callable(attach):
                attach(self.repo)
            self.stack.addWidget(screen)
        self.load_screen = cast(LoadScreen, self.stack.widget(0))

        self.nav_rail.currentRowChanged.connect(self._on_screen_changed)
        step("Anzeige wird aufgebaut …")
        self.nav_rail.setCurrentRow(0)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.nav_rail)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        # Links wechselnde Meldungen zu jeder Tätigkeit, rechts fest der Zustand (/B40/)
        self.setStatusBar(QStatusBar())
        self.activity = QLabel("Bereit")
        self.statusBar().addPermanentWidget(self.activity)

        set_main_window(self)
        self.set_dark_mode(settings.get_bool(_STATE, "dark"), force=True)
        self._restore_geometry()

    # ------------------------------------------------------------ Navigation/Theme
    def _on_screen_changed(self, index: int) -> None:
        """Wechselt zum gewaehlten Screen und laedt ihn neu, falls er reload() anbietet."""
        self.stack.setCurrentIndex(index)
        self.show_message(f"Screen „{_SCREENS[index][1]}“")
        reload_ = getattr(self.stack.widget(index), "reload", None)
        if callable(reload_):
            reload_()

    def set_busy(self, busy: bool, activity: str) -> None:
        """Während Suche/Download die Navigation sperren (die Eingaben im Screen „Laden“
        sperrt der Screen selbst) und den Zustand rechts in der Statusleiste zeigen."""
        self.nav_rail.setEnabled(not busy)
        self.activity.setText(activity)

    def search(self, url: str) -> None:
        """Wechselt zum Screen „Laden“ und durchsucht ``url`` (aus dem Verlauf)."""
        self.nav_rail.setCurrentRow(0)
        self.load_screen.start_scan(url)

    def set_dark_mode(self, dark: bool, *, force: bool = False) -> None:
        """Hell-/Dunkelmodus setzen (Umschalter im Screen "Einstellungen"), tauscht
        das Stylesheet und ruft retheme() der Screens auf; gemerkt in state.ini."""
        if dark == self.dark_mode and not force:
            return
        self.dark_mode = dark
        settings.set(_STATE, "dark", dark)
        if not force:
            self.show_message("Dunkelmodus an" if dark else "Dunkelmodus aus")
        apply_theme(cast(QApplication, QApplication.instance()), dark=dark)
        for index in range(self.stack.count()):
            retheme = getattr(self.stack.widget(index), "retheme", None)
            if callable(retheme):
                retheme()

    def reset_settings(self) -> None:
        """Loescht alle gespeicherten GUI-Eingaben aus state.ini und setzt die
        Eingabefelder aller Screens auf ihre Standardwerte zurueck."""
        answer = QMessageBox.question(
            self,
            "Eingaben zuruecksetzen?",
            "Alle gespeicherten Eingaben (letzte Adresse, Filter, Fenstergröße, "
            "Spaltenbreiten, Dunkelmodus) werden aus state.ini gelöscht. Der Verlauf in "
            "der Datenbank bleibt.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.show_message("Zurücksetzen abgebrochen")
            return

        settings.reset()
        for index in range(self.stack.count()):
            restore = getattr(self.stack.widget(index), "_restore_settings", None)
            if callable(restore):
                restore()
        self.show_message("Gespeicherte Eingaben zurueckgesetzt.")

    # ------------------------------------------------------------ Fenstergröße
    def _restore_geometry(self) -> None:
        """Normalgröße/-lage aus state.ini, gedeckelt auf den verfügbaren Bildschirm;
        maximiert wird erst beim Anzeigen (``show_initial``)."""
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(settings.get_int(_STATE, "width", 1200), screen.width())
        height = min(settings.get_int(_STATE, "height", 780), screen.height())
        rect = QRect(
            settings.get_int(_STATE, "x", screen.x() + (screen.width() - width) // 2),
            settings.get_int(_STATE, "y", screen.y() + (screen.height() - height) // 2),
            width,
            height,
        )
        if not screen.intersects(rect):
            rect.moveCenter(screen.center())  # Bildschirm von damals fehlt
        self.setGeometry(rect)

    def show_initial(self) -> None:
        """Erstes Anzeigen: maximiert, wenn es beim letzten Beenden so war."""
        if settings.get_bool(_STATE, "maximized"):
            self.showMaximized()
        else:
            self.show()

    def _save_geometry(self) -> None:
        """Normalgröße (auch im maximierten Zustand) und Maximiert-Zustand merken."""
        rect = self.normalGeometry() if self.isMaximized() else self.geometry()
        settings.set(_STATE, "x", rect.x())
        settings.set(_STATE, "y", rect.y())
        settings.set(_STATE, "width", rect.width())
        settings.set(_STATE, "height", rect.height())
        settings.set(_STATE, "maximized", self.isMaximized())

    # ------------------------------------------------------------ Beenden
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt-Signatur)
        """Beim Schliessen: Rückfrage (nur von Hand), laufende Suche/Downloads abbrechen,
        Eingaben und Fenstergröße nach state.ini schreiben."""
        detail = "Laufende Downloads werden abgebrochen." if self.load_screen.busy else ""
        if not confirm_quit(self, event, detail):  # nur beim Schließen von Hand (X)
            return
        for index in range(self.stack.count()):
            shutdown = getattr(self.stack.widget(index), "shutdown", None)
            if callable(shutdown):
                shutdown()
        if self.isVisible():
            self._save_geometry()
        for index in range(self.stack.count()):
            persist = getattr(self.stack.widget(index), "persist_settings", None)
            if callable(persist):
                persist()
        settings.save()
        super().closeEvent(event)

    def show_message(self, text: str, timeout_ms: int = SNACKBAR_TIMEOUT_MS) -> None:
        """Kurzzeitige Meldung (z.B. Ergebnis einer abgeschlossenen Aktion)."""
        self.statusBar().showMessage(text, timeout_ms)

    def show_status(self, text: str) -> None:
        """Dauerhafte Statuszeile (z.B. laufender Fortschritt), kein Auto-Timeout."""
        self.statusBar().showMessage(text)
