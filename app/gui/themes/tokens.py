"""Farb-Tokens des Styles, je einmal fuer Hell und Dunkel.

Die Namen beschreiben die *Rolle* einer Farbe, nicht ihren Farbwert (also
``accent`` statt ``blue``), damit Hell/Dunkel dieselben Schluessel teilen und
Screen-Themes ihre Sonderregeln aus derselben Palette speisen koennen:

    from app.gui.themes.tokens import palette

    p = palette(dark=dark)
    my_qss = f"QLabel#badge {{ color: {p.accent}; }}"

``build_base_qss()`` in ``base_theme.py`` setzt genau diese Felder in die
app-weiten Regeln ein.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    """Rollenbasierte Farbpalette fuer genau einen Modus (hell oder dunkel)."""

    # Flaechen
    window_bg: str  # Hauptfenster / generische QWidget-Flaeche
    toolbar_bg: str  # QToolBar
    rail_bg: str  # Navigationsleiste (QListWidget#navRail)
    panel_bg: str  # gerundete Inhaltskarte (QFrame#panel)
    field_bg: str  # Eingabefelder, Listen, Trees

    # Text
    text: str  # Standard-Vordergrund
    subtle_text: str  # Sekundaertext (Spaltenkopf, Zeilen-Beiwerk)
    status_text: str  # QStatusBar (kursiv)

    # Linien / Auswahl / Fokus
    border: str  # 1px-Rahmen an Feldern, Karten, Tabs
    selection_bg: str  # markierte Zeile / selektierter Text
    focus_border: str  # Rahmen eines fokussierten Feldes

    # Akzent-Button (gefuellt)
    accent: str
    accent_hover: str
    accent_text: str  # Beschriftung auf der Akzentflaeche

    # Deaktivierter Button
    disabled_bg: str
    disabled_text: str

    # Flacher / Text-Button
    flat_text: str
    flat_hover_bg: str

    # QToolButton
    toolbtn_hover_bg: str

    # Zerstoerende Aktion (roter Button, [destructive="true"])
    destructive: str
    destructive_hover: str

    # qtawesome-Icons (statische Bitmaps, keine QSS-Vererbung -> fester Ton)
    icon: str


LIGHT = Palette(
    window_bg="#fafafa",
    toolbar_bg="#f3f4f6",
    rail_bg="#eceff3",
    panel_bg="#f1f2f4",
    field_bg="#ffffff",
    text="#1a1c1e",
    subtle_text="#6b6f76",
    status_text="#5f6368",
    border="#c8cbd0",
    selection_bg="#d3e3ff",
    focus_border="#1565c0",
    accent="#1565c0",
    accent_hover="#1976d2",
    accent_text="#ffffff",
    disabled_bg="#cfd2d6",
    disabled_text="#8a8d92",
    flat_text="#1565c0",
    flat_hover_bg="#e8eef7",
    toolbtn_hover_bg="#e4e6ea",
    destructive="#c62828",
    destructive_hover="#d32f2f",
    icon="#6b7280",
)

DARK = Palette(
    window_bg="#121316",
    toolbar_bg="#1b1c1f",
    rail_bg="#1b1c1f",
    panel_bg="#1e2023",
    field_bg="#232427",
    text="#e2e2e6",
    subtle_text="#9aa0a6",
    status_text="#9aa0a6",
    border="#3a3b3e",
    selection_bg="#2c3c5c",
    focus_border="#4d8dff",
    accent="#4d8dff",
    accent_hover="#6ba0ff",
    accent_text="#04122b",
    disabled_bg="#3a3b3e",
    disabled_text="#77787c",
    flat_text="#93b8ff",
    flat_hover_bg="#23364f",
    toolbtn_hover_bg="#2a2c30",
    destructive="#b3261e",
    destructive_hover="#c9302a",
    icon="#6b7280",
)


def palette(*, dark: bool) -> Palette:
    """Palette fuer den gewuenschten Modus."""
    return DARK if dark else LIGHT
