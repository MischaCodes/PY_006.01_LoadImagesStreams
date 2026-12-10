"""Screen-spezifisches Theme fuer die Screens „Laden“ und „Verlauf“.

``QWidget#plainBox`` ist ein durchsichtiger Container innerhalb eines Panels. Ohne
diese Regel bekaeme er samt seinen Beschriftungen ueber ``QWidget { background: … }``
aus base_theme.py die Fensterfarbe und hoebe sich vom Panel ab.

Waehrend Suche und Download sind die Eingaben im Screen „Laden“ gesperrt (/F42/).
base_theme.py faerbt nur gesperrte Knoepfe um, Eingabefelder und flache Knoepfe saehen
sonst unveraendert aus. Deshalb hier ein sichtbarer gesperrter Zustand.
"""

from __future__ import annotations

from app.gui.themes.tokens import DARK, LIGHT, Palette

_TEMPLATE = """
QWidget#plainBox,
QWidget#plainBox QLabel,
QWidget#plainBox QCheckBox {{ background: transparent; }}
#LoadScreen QLineEdit:disabled,
#LoadScreen QComboBox:disabled,
#LoadScreen QSpinBox:disabled {{
    background: {p.disabled_bg};
    color: {p.disabled_text};
}}
#LoadScreen QPushButton[flat="true"]:disabled,
#LoadScreen QCheckBox:disabled {{ color: {p.disabled_text}; }}
"""


def _build(palette: Palette) -> str:
    """QSS mit den Farben der Palette."""
    return _TEMPLATE.format(p=palette)


LIGHT_QSS = _build(LIGHT)

DARK_QSS = _build(DARK)
