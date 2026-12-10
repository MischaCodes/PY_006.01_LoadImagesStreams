"""Startfenster beim Programmstart – in allen MWG-Projekten gleich (siehe
STYLE_CHECKLIST.md „Struktur“).

Erscheint sofort nach dem Anlegen der ``QApplication``: Programmname, ein fester
Hinweis (Standard „Daten werden geladen …“, ohne Datenbank z. B. „Programm wird
gestartet …“) und darunter, was gerade geladen wird (``step``). So sieht man beim
Öffnen der Datenbank und beim Aufbau der Screens nicht eine Weile gar nichts.
``done(window)`` schließt es, sobald das Hauptfenster da ist – frühestens aber nach
der Mindestdauer. Farben hell/dunkel wie das gespeicherte Theme (das Stylesheet der
App gilt hier noch nicht, daher eigene neutrale Farben).

Die Mindestdauer (Standard 5 s, 0 = nur bis das Programm bereit ist) ist im Screen
„Einstellungen“, Gruppe „Darstellung“, änderbar (``SplashDurationSetting``). Sie
steht in einer eigenen kleinen Datei ``startup_splash.ini`` im Datenordner – beim
Start ist sonst noch nichts lesbar (Datenbank, Backend), und ``state.ini`` schreiben
die Projekte als Ganzes neu bzw. setzen sie mit „Eingaben zurücksetzen“ zurück.

Einbau in ``main()``::

    splash = show_startup_splash(config.APP_NAME, dark=...)
    splash.step("Datenbank wird geöffnet …")
    conn = connect()                      # bei Fehler vor der Meldung: splash.close()
    window = MainWindow(repo, on_step=splash.step)
    window.show()
    splash.done(window)

im ``MainWindow.__init__`` je Screen ``step(screen_step(label))`` vor dem Anlegen und
vor dem ersten ``setCurrentRow(0)`` (lädt den ersten Screen) ein eigener Schritt; im
Screen „Einstellungen“ direkt nach ``self.form.darstellung(…)``::

    self.splash = SplashDurationSetting()
    self.splash.add_to(self.form)         # Zeile in der Gruppe „Darstellung“

sowie ``save(self)`` in „Speichern“, ``restore_default()`` in „Standardwerte“ und
``reload()`` beim Anzeigen.

Projektunabhängig (PySide6 und ``app.dataspace``) – dieselbe Datei liegt in jedem
Projekt unter ``app/gui/widgets/startup_splash.py``.
"""

from __future__ import annotations

import configparser
from typing import Any, Protocol

from PySide6.QtCore import QElapsedTimer, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QSizePolicy,
    QSpinBox,
    QSplashScreen,
    QWidget,
)

from app import dataspace

LOADING = "Daten werden geladen …"
STARTING = "Programm wird gestartet …"
DEFAULT_SECONDS = 5  # Mindestdauer, solange nichts eingestellt ist
MAX_SECONDS = 60
HELP = (
    "Wie lange das Startfenster beim Programmstart mindestens zu sehen ist; "
    "0 = nur bis das Programm bereit ist. Gilt ab dem nächsten Start."
)
_FILE = "startup_splash.ini"
_SECTION = "startfenster"
_KEY = "mindestdauer_s"
_SIZE = (460, 150)
# Hintergrund, Rahmen, Text, Ladeschritt
_LIGHT = ("#f5f6f7", "#c9ccd1", "#202124", "#6b6f76")
_DARK = ("#202124", "#3c4043", "#e8eaed", "#9aa0a6")


# ---------------------------------------------------------------- Mindestdauer
def min_seconds() -> int:
    """Eingestellte Mindestdauer in Sekunden (fehlt oder unlesbar: Standard)."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(dataspace.DATA_DIR / _FILE, encoding="utf-8")
        value = parser.getint(_SECTION, _KEY, fallback=DEFAULT_SECONDS)
    except OSError, configparser.Error, ValueError:
        return DEFAULT_SECONDS
    return min(MAX_SECONDS, max(0, value))


def set_min_seconds(seconds: int) -> None:
    """Speichert die Mindestdauer (atomar); ``OSError``, wenn das nicht geht."""
    seconds = min(MAX_SECONDS, max(0, int(seconds)))
    path = dataspace.DATA_DIR / _FILE
    text = (
        "# Startfenster (app/gui/widgets/startup_splash.py) – im Screen „Einstellungen“\n"
        f"# änderbar.\n[{_SECTION}]\n{_KEY} = {seconds}\n"
    )
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


class _Form(Protocol):
    """Was ``SplashDurationSetting`` vom gemeinsamen ``SettingsForm`` braucht."""

    current_form: Any

    def row(  # noqa: D102
        self, form: Any, label: str, field: QWidget, help_text: str = "", default: object = None
    ) -> Any: ...


class SplashDurationSetting:
    """Zeile „Startfenster“ im Screen „Einstellungen“: Mindestdauer in Sekunden."""

    def __init__(self) -> None:
        """Legt das Zahlenfeld mit dem gespeicherten Wert an."""
        self.field = QSpinBox()
        self.field.setRange(0, MAX_SECONDS)
        self.field.setSuffix(" s")
        self.field.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.field.setToolTip(HELP)
        self.reload()

    def add_to(self, form: _Form) -> None:
        """Hängt die Zeile an die zuletzt angelegte Gruppe an („Darstellung“)."""
        form.row(form.current_form, "Startfenster", self.field, HELP, f"{DEFAULT_SECONDS} s")

    def reload(self) -> None:
        """Zeigt den gespeicherten Wert (ungespeicherte Änderungen verfallen)."""
        self.field.setValue(min_seconds())

    def restore_default(self) -> None:
        """Trägt den Standard nur ins Formular ein."""
        self.field.setValue(DEFAULT_SECONDS)

    def save(self, parent: QWidget | None = None) -> bool:
        """Speichert den Wert, falls geändert. Scheitert das Schreiben: Warnung und
        ``False`` (der Screen bricht „Speichern“ dann ab)."""
        if self.field.value() == min_seconds():
            return True
        try:
            set_min_seconds(self.field.value())
        except OSError as exc:
            QMessageBox.warning(parent, "Nicht gespeichert", f"{_FILE} nicht geschrieben: {exc}")
            return False
        return True


# ---------------------------------------------------------------- Startfenster
def screen_step(label: str) -> str:
    """Ladeschritt für einen Screen aus seiner Beschriftung in ``_SCREENS``
    („Stammdaten (Genres, …)“ → „Lade Stammdaten …“)."""
    return f"Lade {' '.join(label.split()).split(' (')[0]} …"


class StartupSplash(QSplashScreen):
    """Startfenster mit Programmname, festem Hinweis und dem aktuellen Ladeschritt."""

    def __init__(
        self,
        app_name: str,
        *,
        dark: bool,
        message: str = LOADING,
        min_ms: int | None = None,
    ) -> None:
        """Zeichnet Programmname und Hinweis in hellen bzw. dunklen Farben.
        ``min_ms`` ersetzt die eingestellte Mindestdauer (Tests)."""
        background, border, text, subtle = _DARK if dark else _LIGHT
        pixmap = QPixmap(*_SIZE)
        pixmap.fill(QColor(background))
        painter = QPainter(pixmap)
        painter.setPen(QColor(border))
        painter.drawRect(pixmap.rect().adjusted(0, 0, -1, -1))
        font = QFont()
        font.setPointSize(16)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(text))
        painter.drawText(QRect(0, 22, _SIZE[0], 40), Qt.AlignmentFlag.AlignHCenter, app_name)
        font.setPointSize(11)
        font.setBold(False)
        painter.setFont(font)
        painter.drawText(QRect(0, 66, _SIZE[0], 30), Qt.AlignmentFlag.AlignHCenter, message)
        painter.end()
        super().__init__(pixmap)
        self.setWindowTitle(app_name)
        self._step_color = QColor(subtle)
        self._min_ms = min_seconds() * 1000 if min_ms is None else min_ms
        self._shown = QElapsedTimer()

    def showEvent(self, event) -> None:  # noqa: ANN001, N802 (Qt-Signatur)
        """Startet die Mindestdauer mit dem ersten Erscheinen."""
        if not self._shown.isValid():
            self._shown.start()
        super().showEvent(event)

    def step(self, text: str) -> None:
        """Zeigt unten, was gerade geladen wird, und zeichnet sofort neu (die
        Ereignisschleife läuft beim Laden noch nicht)."""
        self.showMessage(
            f"{text}\n",
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
            self._step_color,
        )
        QApplication.processEvents()

    def done(self, window: QWidget) -> None:
        """Schließt das Startfenster, sobald ``window`` angezeigt ist – frühestens nach
        der Mindestdauer; bis dahin steht „Fertig“ als letzter Schritt da."""
        remaining = self._min_ms - (self._shown.elapsed() if self._shown.isValid() else 0)
        if remaining <= 0:
            self.finish(window)
            return
        self.step("Fertig")
        QTimer.singleShot(remaining, self, lambda: self.finish(window))


def show_startup_splash(
    app_name: str, *, dark: bool, message: str = LOADING, min_ms: int | None = None
) -> StartupSplash:
    """Zeigt das Startfenster sofort an."""
    splash = StartupSplash(app_name, dark=dark, message=message, min_ms=min_ms)
    splash.show()
    splash.step("Bitte warten …")
    return splash
