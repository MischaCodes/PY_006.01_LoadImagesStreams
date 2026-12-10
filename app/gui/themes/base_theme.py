"""App-weite/gemeinsame QSS-Regeln: Hauptfenster, Toolbar, Navigationsleiste,
Statuszeile sowie die generischen Bausteine aus app/gui/widgets/common.py (Panel,
Sektionstitel, Buttons, Eingaben, Listen), die von allen Screens gleichermassen
genutzt werden.

Die Farbwerte kommen aus app/gui/themes/tokens.py; ``build_base_qss(palette)``
setzt sie in die Regeln ein. Screen-spezifische Ergaenzungen/Ueberschreibungen
gehoeren in die jeweilige ``<screen>_theme.py`` (siehe app/gui/themes/__init__.py).
"""

from __future__ import annotations

from pathlib import Path

from app.gui.themes.tokens import DARK, LIGHT, Palette

# Ohne eigene ::indicator-Regel zeichnet Qt bei gesetztem Stylesheet fuer QCheckBox
# nur den Haken - ein nicht angehaktes Kaestchen war unsichtbar. Sobald ::indicator
# gestylt wird, entfaellt auch der eingebaute Haken, daher ein eigenes SVG.
_CHECK = (Path(__file__).parent / "assets" / "checkbox-check.svg").as_posix()

_TEMPLATE = """
QMainWindow, QWidget {{
    background: {p.window_bg};
    color: {p.text};
    font-size: 13px;
}}
QToolBar {{
    background: {p.toolbar_bg};
    border: none;
    padding: 6px 12px;
    spacing: 8px;
}}
QStatusBar {{
    color: {p.status_text};
    font-style: italic;
}}

QListWidget#navRail {{
    background: {p.rail_bg};
    border: none;
    outline: none;
    padding: 8px 0;
}}
QListWidget#navRail::item {{
    padding: 7px 5px;
    border-radius: 12px;
    margin: 4px 15px;
}}
QListWidget#navRail::item:selected {{
    background: {p.selection_bg};
    color: {p.text};
}}

QFrame#panel {{
    background: {p.panel_bg};
    border-radius: 18px;
}}
QFrame#row {{ background: transparent; }}

QLabel#sectionTitle {{
    font-size: 17px;
    font-weight: 600;
}}
QLabel#columnHeader {{
    color: {p.subtle_text};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#rowSupporting {{
    color: {p.subtle_text};
    font-size: 11px;
}}

QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox,
QListWidget, QListView, QTreeWidget, QTreeView {{
    background: {p.field_bg};
    color: {p.text};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: {p.selection_bg};
    selection-color: {p.text};
}}
QListWidget, QListView {{ padding: 4px; }}
QListWidget::item, QListView::item, QTreeView::item {{
    padding: 6px 8px;
    border-radius: 6px;
}}
QListWidget::item:selected, QListView::item:selected, QTreeView::item:selected {{
    background: {p.selection_bg};
    color: {p.text};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus,
QComboBox:focus, QSpinBox:focus {{
    border: 1px solid {p.focus_border};
}}

QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 12px; }}

QPushButton {{
    background: {p.accent};
    color: {p.accent_text};
    border: none;
    border-radius: 16px;
    padding: 8px 20px;
}}
QPushButton:hover {{ background: {p.accent_hover}; }}
QPushButton:disabled {{ background: {p.disabled_bg}; color: {p.disabled_text}; }}
QPushButton[flat="true"] {{
    background: transparent;
    color: {p.flat_text};
}}
QPushButton[flat="true"]:hover {{ background: {p.flat_hover_bg}; }}

QPushButton[destructive="true"] {{ background: {p.destructive}; color: #ffffff; }}
QPushButton[destructive="true"]:hover {{ background: {p.destructive_hover}; }}
QPushButton[destructive="true"]:disabled {{
    background: {p.disabled_bg};
    color: {p.disabled_text};
}}

QToolButton {{
    border: none;
    border-radius: 8px;
    padding: 6px;
}}
QToolButton:hover {{ background: {p.toolbtn_hover_bg}; }}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {p.subtle_text};
    border-radius: 4px;
    background: {p.field_bg};
}}
QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked {{
    background: {p.accent};
    border-color: {p.accent};
    image: url("{check}");
}}
QCheckBox::indicator:disabled {{ border-color: {p.border}; background: transparent; }}
"""


def build_base_qss(palette: Palette) -> str:
    """App-weites Stylesheet fuer die uebergebene Palette."""
    return _TEMPLATE.format(p=palette, check=_CHECK)


LIGHT_QSS = build_base_qss(LIGHT)
DARK_QSS = build_base_qss(DARK)

# Checkboxen, Radiobuttons, Scrollbalken und Slider einheitlich und gut sichtbar
# (gemeinsame Datei, siehe controls_theme.py) – als Letztes, damit sie gewinnen.
from . import controls_theme  # noqa: E402

LIGHT_QSS += controls_theme.LIGHT_QSS
DARK_QSS += controls_theme.DARK_QSS
