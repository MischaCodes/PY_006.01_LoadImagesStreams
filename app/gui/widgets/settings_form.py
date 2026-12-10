"""Gemeinsamer Aufbau des Screens „Einstellungen“ – in allen MWG-Projekten gleich
(Vorbild: PY_003.01_PersonalVideoRecorder, siehe STYLE_CHECKLIST.md „Einstellungen“):

* ein scrollbares Formular; oben die Gruppe „Darstellung“ (Dunkelmodus – wirkt
  sofort, ohne „Speichern“), darunter je Gruppe eine Überschrift
  (``QLabel#sectionTitle``) und ein ``QFormLayout``;
* Beschriftungen rechtsbündig und in **allen** Gruppen gleich breit, damit die
  Eingabefelder überall an derselben Position beginnen (``finish``);
* unter jedem Feld ein Hinweis (``QLabel#columnHeader``): Erklärung plus
  „Standard: …“; die Erklärung steht zusätzlich als Tooltip am Feld;
* unten links „Standardwerte“ (trägt die Standards nur ins Formular ein),
  rechts „Speichern“ (übernimmt alle Werte auf einmal). Beides meldet der
  Screen per Snackbar. Hat ein Projekt nichts zu speichern (nur Darstellung),
  bleibt die Knopfzeile ausgeblendet (``connect_buttons`` nicht aufrufen);
* gespeicherte Eingaben (Suchtexte, Ordner, Spaltenbreiten …) setzt die Gruppe
  „Gespeicherte Eingaben“ zurück (``gespeicherte_eingaben``) – kein Knopf in
  einer Toolbar.

Projektunabhängig (nur PySide6) – dieselbe Datei liegt in jedem Projekt unter
``app/gui/widgets/settings_form.py``.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


def default_text(value: object) -> str:
    """Standardwert für den Hinweis: ``True``/``False`` als „an“/„aus“, leer als „leer“."""
    if isinstance(value, bool):
        return "an" if value else "aus"
    return str(value) or "leer"


class SettingsForm(QWidget):
    """Formular des Screens „Einstellungen“ samt Knopfzeile (siehe Modul-Docstring)."""

    def __init__(self) -> None:
        """Baut Scrollbereich und Knopfzeile; die Gruppen fügt der Screen mit
        ``darstellung``/``section``/``row`` hinzu und ruft danach ``finish`` auf."""
        super().__init__()
        self._labels: list[QLabel] = []
        self._captions: list[tuple[QLabel, QWidget]] = []  # Beschriftung, ihr Feld
        self.current_form: QFormLayout | None = None  # zuletzt mit section() angelegt

        # Scrollbereich und Inhalt durchsichtig – sonst hebt sich das Formular mit
        # eigener Hintergrundfarbe vom umgebenden Panel ab. Nur per Objektname, damit
        # Eingabefelder ihren Hintergrund behalten.
        self._body = QWidget()
        self._body.setObjectName("settingsBody")
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(4, 4, 4, 4)
        self._body_layout.setSpacing(18)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self._body)
        scroll.setObjectName("settingsScroll")
        scroll.viewport().setObjectName("settingsBody")
        # „.QWidget" trifft nur reine Container (keine Unterklassen wie QLineEdit) –
        # manche Themes geben jedem QWidget einen eigenen Hintergrund.
        scroll.setStyleSheet(
            "QScrollArea#settingsScroll, QScrollArea#settingsScroll .QWidget, "
            "QScrollArea#settingsScroll QLabel, QScrollArea#settingsScroll QCheckBox "
            "{ background: transparent; }"
        )

        self.defaults_button = QPushButton("Standardwerte")
        self.defaults_button.setToolTip(
            "Trägt für alle Einstellungen den Standardwert ins Formular ein – "
            "übernommen wird erst mit „Speichern“."
        )
        self.save_button = QPushButton("Speichern")
        self._buttons = buttons = QWidget()
        buttons.setVisible(False)  # erst connect_buttons() blendet sie ein
        buttons.setStyleSheet(".QWidget { background: transparent; }")
        button_row = QHBoxLayout(buttons)
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.addWidget(self.defaults_button)
        button_row.addStretch(1)
        button_row.addWidget(self.save_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(scroll, 1)
        layout.addWidget(buttons)

    # ------------------------------------------------------------------ Aufbau
    def connect_buttons(
        self, *, on_defaults: Callable[[], None], on_save: Callable[[], None]
    ) -> None:
        """Verbindet „Standardwerte“ und „Speichern“ mit den Handlern des Screens
        und blendet die Knopfzeile ein."""
        self.defaults_button.clicked.connect(on_defaults)
        self.save_button.clicked.connect(on_save)
        self._buttons.setVisible(True)

    def section(self, title: str, note: str = "") -> QFormLayout:
        """Neue Gruppe mit Überschrift und optionaler Erklärung darunter; liefert
        das Formular, in das ``row``/``wide`` die Zeilen setzen."""
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        self._body_layout.addWidget(heading)
        if note:
            text = QLabel(note)
            text.setObjectName("columnHeader")
            text.setWordWrap(True)
            self._body_layout.addWidget(text)
        host = QWidget()
        form = QFormLayout(host)
        # oben statt mittig: die Zeile umfasst Feld + Hinweis, die Beschriftung gehört
        # neben das Feld (Höhe gleicht _align_labels an)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setVerticalSpacing(16)
        self._body_layout.addWidget(host)
        self.current_form = form
        return form

    def row(
        self,
        form: QFormLayout,
        label: str,
        field: QWidget,
        help_text: str = "",
        default: object | None = None,
    ) -> QLabel:
        """Formularzeile: Beschriftung + Feld, darunter der Hinweis aus Erklärung
        und „Standard: …“ (``default`` = ``None``: ohne Standardangabe). Liefert den
        Hinweis (ausgeblendet, solange leer) – ``set_hint`` füllt ihn nachträglich."""
        if help_text:
            field.setToolTip(help_text)
        # Feld und Hinweis in einer Zelle: der Hinweis sitzt dicht unter seinem Feld,
        # der Abstand zur nächsten Zeile bleibt der des Formulars.
        cell = QWidget()
        cell_layout = QVBoxLayout(cell)
        cell_layout.setContentsMargins(0, 0, 0, 0)
        cell_layout.setSpacing(10)
        cell_layout.addWidget(field)
        hint = QLabel()
        hint.setObjectName("columnHeader")
        hint.setWordWrap(True)
        cell_layout.addWidget(hint)
        caption = self._label(label)
        self._captions.append((caption, field))
        form.addRow(caption, cell)
        self.set_hint(hint, help_text, None if default is None else default_text(default))
        return hint

    @staticmethod
    def set_hint(hint: QLabel, help_text: str, standard: str | None) -> None:
        """Setzt den Hinweis unter einem Feld: Erklärung plus „(Standard: …)“; ohne
        beides bleibt er ausgeblendet."""
        text = help_text
        if standard is not None:
            text = f"{help_text} (Standard: {standard})" if help_text else f"Standard: {standard}"
        hint.setText(text)
        hint.setVisible(bool(text))

    def wide(self, form: QFormLayout, widget: QWidget) -> None:
        """Zeile in der Feldspalte ohne Beschriftung (z. B. Aktionsknöpfe einer Gruppe)."""
        form.addRow(self._label(""), widget)

    def darstellung(self, dark: bool, on_toggle: Callable[[bool], None]) -> QCheckBox:
        """Gruppe „Darstellung“ mit dem Dunkelmodus – wirkt sofort, nicht erst mit
        „Speichern“. Liefert die Checkbox, damit ``reload`` sie nachführen kann."""
        form = self.section("Darstellung")
        checkbox = QCheckBox()
        checkbox.setChecked(dark)
        checkbox.toggled.connect(on_toggle)
        self.row(form, "Dunkelmodus", checkbox)
        return checkbox

    def gespeicherte_eingaben(self, on_reset: Callable[[], None]) -> QPushButton:
        """Gruppe „Gespeicherte Eingaben“ mit dem Knopf zum Zurücksetzen (die
        Rückfrage stellt ``on_reset``). Liefert den Knopf."""
        form = self.section("Gespeicherte Eingaben")
        reset = QPushButton("Zurücksetzen …")
        reset.clicked.connect(on_reset)
        holder = QWidget()
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.addWidget(reset)
        holder_layout.addStretch(1)
        self.row(
            form,
            "Eingaben",
            holder,
            "Vergisst die zuletzt verwendeten Eingaben aller Screens (Ordner, Suchtexte, "
            "Optionen, Spaltenbreiten) – die Einstellungen hier bleiben.",
        )
        return reset

    def finish(self) -> None:
        """Schließt den Aufbau ab: Beschriftungen aller Gruppen gleich breit, Rest-Stretch."""
        self._body_layout.addStretch(1)
        self._align_labels()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt-Signatur)
        """Breiten beim Anzeigen erneut abgleichen: erst dann gilt die Schrift aus dem
        Stylesheet – vorher gemessen, schnitte sie die längste Beschriftung ab."""
        self._align_labels()
        super().showEvent(event)

    def _align_labels(self) -> None:
        """Alle Beschriftungen so breit wie die längste, damit die Eingabefelder in
        jeder Gruppe an derselben Position beginnen."""
        for label in self._labels:
            label.setMinimumWidth(0)
            label.setMaximumWidth(16777215)
            label.ensurePolished()
        width = max((label.sizeHint().width() for label in self._labels), default=0)
        for label in self._labels:
            label.setFixedWidth(width)
        # so hoch wie das Feld daneben – der Text steht dann mittig auf Höhe des Felds
        for caption, field in self._captions:
            field.ensurePolished()
            caption.setFixedHeight(max(field.sizeHint().height(), caption.sizeHint().height()))

    def _label(self, text: str) -> QLabel:
        """Beschriftung einer Formularzeile – gemerkt für die einheitliche Breite."""
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._labels.append(label)
        return label
