"""Hell/Dunkel-Theme, aufgeteilt in eine Basis und ein Modul pro Screen.

base_theme.py enthaelt die app-weiten/gemeinsamen Regeln (Hauptfenster,
Toolbar, Navigationsleiste, generische Panel-/Button-/Listen-Bausteine) und
speist sie aus den Farb-Tokens in tokens.py. Jede ``<screen>_theme.py``
korrespondiert mit der gleichnamigen Datei unter app/gui/screens/ (z.B.
load_screen.py <-> load_theme.py) und ist der vorgesehene Ort fuer
Anpassungen, die nur diesen einen Screen betreffen sollen.

apply_theme() reiht alle Module zu einem einzigen Stylesheet aneinander, das
Qt nur als Ganzes pro QApplication setzen kann. Neuen Screen ergaenzen:
``<screen>_theme.py`` mit ``LIGHT_QSS`` / ``DARK_QSS`` anlegen (auch wenn
leer) und hier in ``_THEME_MODULES`` eintragen.
"""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from . import base_theme, load_theme

_THEME_MODULES = [
    base_theme,
    load_theme,
]


def apply_theme(app: QApplication, *, dark: bool) -> None:
    """Reiht LIGHT_QSS bzw. DARK_QSS aller Theme-Module aneinander, setzt sie als App-Stylesheet."""
    # Fusion statt des Windows-11-Stils: der zeichnet eine markierte Tabellenzeile
    # je Zelle als eigenen Kasten mit Akzentstrich.
    app.setStyle("Fusion")
    attr = "DARK_QSS" if dark else "LIGHT_QSS"
    qss = "\n".join(getattr(module, attr) for module in _THEME_MODULES)
    app.setStyleSheet(qss)
