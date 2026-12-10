"""Wiederverwendbare Bausteine fuer den Aufbau der Screen-Oberflaechen:
ein fest gewaehlter Icon-Stil (qtawesome/mdi6), der Panel-Rahmen, die
Sektionsueberschrift, kleine Formularhelfer, Tabellenspalten-Persistenz mit
Fuellspalte (``persist_columns``, aus PY_003.03_VideoCatalogue) sowie der Zugriff
auf Statuszeile/Snackbar des Hauptfensters.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import qtawesome as qta
import shiboken6
from PySide6.QtCore import QByteArray, QEvent, QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.gui.themes.tokens import LIGHT
from app.settings import settings

if TYPE_CHECKING:
    from app.gui.main_window import MainWindow

_main_window: MainWindow | None = None


def set_main_window(window: MainWindow) -> None:
    """Merkt sich das Hauptfenster global, damit snackbar()/set_status() darauf zugreifen."""
    global _main_window
    _main_window = window


def get_main_window() -> MainWindow | None:
    """Liefert das per set_main_window() gemerkte Hauptfenster (None vor dessen Aufbau)."""
    return _main_window


def snackbar(text: str) -> None:
    """Kurzzeitige Meldung in der Statusleiste des Hauptfensters."""
    if _main_window is not None:
        _main_window.show_message(text)


def set_status(text: str) -> None:
    """Dauerhafte Statuszeile (laufender Vorgang), kein Auto-Timeout."""
    if _main_window is not None:
        _main_window.show_status(text)


def icon(name: str, color: str | None = None) -> QIcon:
    """qtawesome rendert Icons als statische Bitmaps (keine QSS-Vererbung wie bei
    QLabel-Text), daher ein fest gewaehlter, themeneutraler Grauton als Standard."""
    return qta.icon(f"mdi6.{name}", color=color or LIGHT.icon)


def section_title(text: str, icon_name: str) -> QWidget:
    """Zeile aus Icon und Titeltext, als Kopf eines Screens gedacht."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)

    icon_label = QLabel()
    icon_label.setPixmap(icon(icon_name).pixmap(26, 26))
    layout.addWidget(icon_label)

    title_label = QLabel(text)
    title_label.setObjectName("sectionTitle")
    layout.addWidget(title_label)
    layout.addStretch(1)
    return row


def column_header(text: str) -> QLabel:
    """Kleine Spaltenueberschrift innerhalb eines Panels."""
    label = QLabel(text)
    label.setObjectName("columnHeader")
    return label


def labeled(text: str, field: QWidget) -> QWidget:
    """Formularzeile: Beschriftung ueber dem Eingabefeld."""
    row = QWidget()
    layout = QVBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    layout.addWidget(column_header(text))
    layout.addWidget(field)
    return row


def checkbox_row(text: str, checked: bool = False) -> QCheckBox:
    """Erstellt eine beschriftete Checkbox mit optionalem Anfangszustand."""
    checkbox = QCheckBox(text)
    checkbox.setChecked(checked)
    return checkbox


def panel(*widgets: QWidget) -> QFrame:
    """Abgerundete Inhaltsflaeche (siehe QFrame#panel in app/gui/themes/base_theme.py)."""
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 20, 20, 20)
    layout.setSpacing(14)
    for w in widgets:
        layout.addWidget(w)
    return frame


# ------------------------------------------------------------------ Tabellen
_TABLES_STATE = "state.tables"


class _StretchFiller(QObject):
    """Ersatz fuer ``QHeaderView.Stretch``, das beide Raender der Spalte gegen
    manuelles Verschieben sperrt (siehe STYLE_CHECKLIST.md, Abschnitt
    Tabellenspalten; uebernommen aus PY_003.03_VideoCatalogue). ``column`` bleibt
    ``Interactive``; die Restbreite wird bei Resize/Show von Header oder Tabelle,
    beim Verstellen einer anderen Spalte und beim Auftauchen der Bildlaufleiste
    nachgezogen."""

    def __init__(self, header: QHeaderView, table: QTableWidget, column: int) -> None:
        """Merkt sich Header, Tabelle und Fuellspalte."""
        super().__init__(header)
        self._header = header
        self._table = table
        self._column = column
        self._filling = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt-Signatur)
        """Loest bei Resize-/Show-Ereignissen von Header/Tabelle das Nachfuellen aus."""
        if watched in (self._header, self._table) and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            self.fill()
        return False

    def on_section_resized(self, index: int, old: int, new: int) -> None:
        """Andere Spalte verstellt -> Restbreite nachziehen. Fuellspalte selbst von Hand
        verstellt -> rechte Nachbarspalte gleicht aus (sonst Luecke/Ueberlauf); die
        eigene programmatische Verstellung durch fill() (``_filling``) zaehlt nicht."""
        if index != self._column:
            self.fill()
            return
        if self._filling or old == new:
            return
        header = self._header
        neighbor = self._column + 1
        if neighbor >= header.count():
            self.fill()
            return
        # Direkt aus der Invariante "Summe == header.width()" statt relativ zu
        # old berechnet - korrigiert so auch einen schon bestehenden Versatz.
        fixed = sum(
            header.sectionSize(i)
            for i in range(header.count())
            if i not in (self._column, neighbor)
        )
        target = max(24, header.width() - fixed - new)
        if target != header.sectionSize(neighbor):
            header.resizeSection(neighbor, target)

    def fill(self) -> None:
        """Zieht die Breite der Fuellspalte auf die verbleibende Restbreite nach."""
        header = self._header
        # Kann nach dem Zerstoeren von Header/Tabelle noch feuern (rangeChanged
        # beim Aufraeumen) - das C++-Objekt ist dann schon weg.
        if not (shiboken6.isValid(header) and shiboken6.isValid(self._table)):
            return
        others = sum(header.sectionSize(i) for i in range(header.count()) if i != self._column)
        remaining = header.width() - others
        if remaining > 20 and remaining != header.sectionSize(self._column):
            self._filling = True
            header.resizeSection(self._column, remaining)
            self._filling = False


def persist_columns(
    table: QTableWidget,
    name: str,
    default_widths: list[int],
    *,
    stretch_col: int,
) -> Callable[[], None]:
    """Spaltenbreiten per Maus verstellbar machen, unter ``[state.tables] <name>`` in
    state.ini merken und beim Start wiederherstellen. ``stretch_col`` fuellt die
    Restbreite, bleibt aber (anders als ``QHeaderView.Stretch``) an beiden Raendern
    mit der Maus verstellbar. Reihenfolge der Spalten bleibt fest (kein Umsortieren
    per Ziehen, siehe STYLE_CHECKLIST.md).

    Gibt eine ``refill``-Funktion zurueck, die der Screen am Ende seines
    ``reload()`` aufrufen soll - der Eventfilter allein erfasst nicht jeden Fall
    (z.B. Fenstergroesse geaendert, waehrend der Screen unsichtbar war)."""
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    for index, width in enumerate(default_widths):
        header.resizeSection(index, width)

    state = settings.get_bytes(_TABLES_STATE, name)
    if state:
        header.restoreState(QByteArray(state))
    # Nach restoreState erzwingen: der gespeicherte Zustand bringt Resize-Mode,
    # stretchLastSection und sectionsMovable mit und koennte sonst eine alte
    # Sperre bzw. Umsortierbarkeit zurueckbringen.
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setStretchLastSection(False)
    header.setSectionsMovable(False)

    filler = _StretchFiller(header, table, stretch_col)
    header.installEventFilter(filler)
    table.installEventFilter(filler)
    header.sectionResized.connect(filler.on_section_resized)
    # Eine durch viele Zeilen entstehende Bildlaufleiste nimmt seitlich Platz
    # weg, ohne ein Resize-Event auf Header/Tabelle auszuloesen.
    table.verticalScrollBar().rangeChanged.connect(lambda *_: filler.fill())

    # settings.set_bytes aendert nur den Speicher (geschrieben wird beim
    # Beenden) - deshalb ohne Debounce bei jeder Verstellung erlaubt.
    header.sectionResized.connect(
        lambda *_: settings.set_bytes(_TABLES_STATE, name, bytes(header.saveState().data()))
    )
    filler.fill()
    return filler.fill
