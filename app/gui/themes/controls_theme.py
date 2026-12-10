"""Gut sichtbare Bedienelemente in Hell und Dunkel: Checkboxen (auch in Listen und
Tabellen), Radiobuttons, Scrollbalken und Schieberegler.

Gemeinsame Datei aller MWG-Projekte – aus ``PY_000.01_ProjectTemplate/template/``
kopieren, nicht abwandeln. Jede ``base_theme.py`` hängt ``LIGHT_QSS``/``DARK_QSS``
von hier **als Letztes** an ihre eigenen Regeln an, damit diese Regeln gewinnen.

Hintergrund: Sobald das App-Stylesheet ``QWidget { background: … }`` setzt,
zeichnet Qt Scrollbalken, Radiobuttons und Slider in der Hintergrundfarbe – im
Dunkelmodus waren sie unsichtbar, im Hellmodus blieb nur ein dünner Rahmen. Hier
bekommen sie deshalb eigene Farben mit deutlichem Kontrast (2px-Rahmen, abgesetzte
Griffe). Das Häkchen ist ein weißes SVG, das einmalig in den Temp-Ordner
geschrieben wird – so braucht die Datei keine Assets und kein qtawesome.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

_CHECK_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    '<path d="M3.2 8.4l3 3 6.6-6.8" fill="none" stroke="#ffffff" stroke-width="2.4" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def _check_path() -> str:
    """Pfad des Häkchen-SVGs (leer, falls es nicht geschrieben werden kann – dann
    bleibt ein angehaktes Kästchen gefüllt ohne Haken, aber weiterhin sichtbar)."""
    path = Path(tempfile.gettempdir()) / "mwg-controls-check.svg"
    try:
        if not path.exists() or path.read_text(encoding="utf-8") != _CHECK_SVG:
            path.write_text(_CHECK_SVG, encoding="utf-8")
    except OSError:
        return ""
    return path.as_posix()


_TEMPLATE = """
QCheckBox, QRadioButton {{ spacing: 7px; }}
QCheckBox::indicator, QAbstractItemView::indicator {{
    width: 14px; height: 14px; border: 2px solid {frame}; border-radius: 4px; background: {field};
}}
QRadioButton::indicator {{
    width: 14px; height: 14px; border: 2px solid {frame}; border-radius: 9px; background: {field};
}}
QCheckBox::indicator:hover, QAbstractItemView::indicator:hover,
QRadioButton::indicator:hover {{ border-color: {accent}; }}
QCheckBox::indicator:checked, QAbstractItemView::indicator:checked {{
    background: {accent}; border-color: {accent}; image: url("{check}");
}}
QCheckBox::indicator:indeterminate, QAbstractItemView::indicator:indeterminate {{
    background: {frame}; border-color: {frame}; image: none;
}}
QRadioButton::indicator:checked {{
    border-color: {accent};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {accent}, stop:0.55 {accent}, stop:0.62 {field}, stop:1 {field});
}}
QCheckBox::indicator:disabled, QAbstractItemView::indicator:disabled,
QRadioButton::indicator:disabled {{ border-color: {disabled}; background: {disabled_bg}; }}
QCheckBox::indicator:checked:disabled, QAbstractItemView::indicator:checked:disabled {{
    background: {disabled}; border-color: {disabled};
}}
QRadioButton::indicator:checked:disabled {{
    border-color: {disabled};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {disabled}, stop:0.55 {disabled}, stop:0.62 {disabled_bg}, stop:1 {disabled_bg});
}}

QScrollBar:vertical {{
    background: {track}; width: 14px; margin: 0; border: none; border-radius: 7px;
}}
QScrollBar:horizontal {{
    background: {track}; height: 14px; margin: 0; border: none; border-radius: 7px;
}}
QScrollBar::handle:vertical {{
    background: {handle}; min-height: 32px; border-radius: 5px; margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {handle}; min-width: 32px; border-radius: 5px; margin: 2px;
}}
QScrollBar::handle:hover {{ background: {handle_hover}; }}
QScrollBar::handle:pressed {{ background: {accent}; }}
QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0; height: 0; border: none; background: none;
}}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QAbstractScrollArea::corner {{ background: transparent; border: none; }}

QSlider::groove:horizontal {{
    height: 6px; background: {track}; border: 1px solid {frame}; border-radius: 3px;
}}
QSlider::groove:vertical {{
    width: 6px; background: {track}; border: 1px solid {frame}; border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {accent}; border: 1px solid {accent}; border-radius: 3px;
}}
QSlider::add-page:vertical {{
    background: {accent}; border: 1px solid {accent}; border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px; margin: -7px 0; border-radius: 9px;
    background: {knob}; border: 2px solid {accent};
}}
QSlider::handle:vertical {{
    height: 16px; margin: 0 -7px; border-radius: 9px;
    background: {knob}; border: 2px solid {accent};
}}
QSlider::handle:hover {{ background: {accent}; }}
QSlider::handle:disabled {{ border-color: {disabled}; background: {disabled_bg}; }}
QSlider::sub-page:disabled, QSlider::add-page:vertical:disabled {{
    background: {disabled}; border-color: {disabled};
}}
"""

_CHECK = _check_path()

LIGHT_QSS = _TEMPLATE.format(
    frame="#5f6368",
    field="#ffffff",
    accent="#1565c0",
    disabled="#b4b9c0",
    disabled_bg="#eceff3",
    track="#e1e4e8",
    handle="#8a9099",
    handle_hover="#5f6368",
    knob="#ffffff",
    check=_CHECK,
)
DARK_QSS = _TEMPLATE.format(
    frame="#aeb3ba",
    field="#2a2c30",
    accent="#4d8dff",
    disabled="#55585e",
    disabled_bg="#1e2023",
    track="#2a2c30",
    handle="#7d838c",
    handle_hover="#aeb3ba",
    knob="#e2e2e6",
    check=_CHECK,
)
