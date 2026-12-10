"""Screen „Einstellungen“ – Aufbau und Ablauf wie in allen MWG-Projekten
(``app/gui/widgets/settings_form.py``, Vorbild PY_003.01_PersonalVideoRecorder,
siehe STYLE_CHECKLIST.md „Einstellungen“):

- **Darstellung** – Hell-/Dunkelmodus (wirkt sofort) und Startfenster.
- **Ablage**, **Suche**, **Größenfilter**, **Netz**, **Programme** – alle Parameter
  aus ``app.config.PARAMS`` (/F70/). „Speichern“ schreibt sie nach config.ini, sie
  gelten ab der nächsten Suche bzw. dem nächsten Download.
- **Datenordner** – Ort von config.ini, state.ini und Datenbank (``data_dir_setting.py``).
- **Gespeicherte Eingaben** – letzte Adresse, Filter, Fenster, Spaltenbreiten
  (mit Rückfrage).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app import config
from app.gui.widgets.common import get_main_window, panel, snackbar
from app.gui.widgets.data_dir_setting import DataDirSetting
from app.gui.widgets.settings_form import SettingsForm
from app.gui.widgets.startup_splash import SplashDurationSetting

Key = tuple[str, str]
_Field = QLineEdit | QComboBox | QSpinBox | QCheckBox


class SettingsScreen(QWidget):
    """Screen „Einstellungen“ (siehe Modul-Docstring)."""

    def __init__(self) -> None:
        """Baut alle Gruppen auf und füllt sie mit den gespeicherten Werten."""
        super().__init__()
        self.setObjectName("SettingsScreen")
        self.fields: dict[Key, _Field] = {}

        self.form = SettingsForm()
        self.dark_cb = self.form.darstellung(False, self._on_dark_toggled)
        self.splash = SplashDurationSetting()  # Mindestdauer des Startfensters
        self.splash.add_to(self.form)

        form = self.form.section("Ablage", "Wohin und wie die Dateien gespeichert werden.")
        self.folder = QLineEdit()
        self._row(
            form,
            "Zielordner",
            ("ablage", "ordner"),
            self.folder,
            button=self._folder_button(self.folder, "Zielordner wählen"),
        )
        for label, key in (("Ordner für Bilder", "bilder_ordner"),
                           ("Ordner für Videos", "videos_ordner"),
                           ("Ordner für Audio", "audio_ordner")):  # fmt: skip
            edit = QLineEdit()
            self._row(form, label, ("ablage", key), edit,
                      button=self._folder_button(edit, f"{label} wählen"))  # fmt: skip
        self._row(form, "Unterordner", ("ablage", "unterordner"), self._combo(config.SUBFOLDERS))
        self._row(form, "Vorhandene Datei", ("ablage", "vorhanden"), self._combo(config.EXISTING))
        self._row(form, "Doppelte ausschließen", ("ablage", "doppelte_ausschliessen"), QCheckBox())

        form = self.form.section(
            "Suche",
            "Was als Bild, Video, Audio oder Stream gilt und wie weit gesucht wird. "
            "Endungen mit Komma oder Leerzeichen trennen.",
        )
        self._row(form, "Bilder", ("suche", "bild_endungen"), QLineEdit())
        self._row(form, "Videos", ("suche", "video_endungen"), QLineEdit())
        self._row(form, "Audio", ("suche", "audio_endungen"), QLineEdit())
        self._row(form, "Streams", ("suche", "stream_endungen"), QLineEdit())
        self._row(form, "Linktiefe", ("suche", "tiefe"), self._spin(("suche", "tiefe")))
        self._row(form, "Max. Seiten", ("suche", "max_seiten"), self._spin(("suche", "max_seiten")))
        self._row(form, "Seiten-Parameter", ("suche", "seiten_parameter"), QLineEdit())
        self._row(
            form,
            "Höchste Seitennummer",
            ("suche", "max_seitennummer"),
            self._spin(("suche", "max_seitennummer")),
        )
        self._row(form, "Mit yt-dlp suchen", ("suche", "ytdlp"), QCheckBox())
        self._row(form, "Funde vorauswählen", ("suche", "vorauswahl"), QCheckBox())

        form = self.form.section(
            "Größenfilter",
            "Kleine Bilder sind meist Symbole oder Zähl-Pixel. Geprüft wird die Größe aus "
            "dem HTML (vor dem Download) und die echte Bildgröße (danach).",
        )
        self._row(
            form,
            "Mindestbreite",
            ("filter", "min_breite"),
            self._spin(("filter", "min_breite"), " px"),
            " px",
        )
        self._row(
            form,
            "Mindesthöhe",
            ("filter", "min_hoehe"),
            self._spin(("filter", "min_hoehe"), " px"),
            " px",
        )
        self._row(
            form,
            "Mindestgröße",
            ("filter", "min_kb"),
            self._spin(("filter", "min_kb"), " KB"),
            " KB",
        )

        form = self.form.section("Netz")
        self._row(form, "Kennung (User-Agent)", ("netz", "user_agent"), QLineEdit())
        self._row(
            form,
            "Zeitlimit",
            ("netz", "timeout_s"),
            self._spin(("netz", "timeout_s"), " s"),
            " s",
        )
        self._row(form, "Gleichzeitig", ("netz", "parallel"), self._spin(("netz", "parallel")))
        self._row(
            form,
            "Wiederholungen",
            ("netz", "wiederholungen"),
            self._spin(("netz", "wiederholungen")),
        )
        self._row(form, "robots.txt beachten", ("netz", "robots"), QCheckBox())
        self._row(form, "Referer senden", ("netz", "referer"), QCheckBox())

        form = self.form.section("Programme")
        self._row(form, "ffmpeg", ("programm", "ffmpeg"), QLineEdit())
        self._row(form, "yt-dlp", ("programm", "ytdlp"), QLineEdit())
        self._row(
            form,
            "Meldungsdauer",
            ("ui", "snackbar_timeout_ms"),
            self._spin(("ui", "snackbar_timeout_ms"), " ms"),
            " ms",
        )

        self.data_dir = DataDirSetting(self)
        self.data_dir.add_to(self.form)
        self.reset_button = self.form.gespeicherte_eingaben(self._on_reset)
        self.form.finish()
        self.form.connect_buttons(on_defaults=self._restore_defaults, on_save=self._save)

        layout = QVBoxLayout(self)
        # ohne Screen-Überschrift – wie der Einstellungs-Screen der übrigen Projekte
        layout.addWidget(panel(self.form))
        self._load(config.raw_values())

    # ------------------------------------------------------------ Aufbau
    def _row(
        self,
        form: QFormLayout,
        label: str,
        key: Key,
        field: _Field,
        unit: str = "",
        button: QPushButton | None = None,
    ) -> None:
        """Formularzeile für einen Parameter: Erklärung und Standard aus ``config.PARAMS``."""
        param = config.PARAMS[key]
        self.fields[key] = field
        default: object = param.default == "true" if param.kind == "bool" else param.default + unit
        widget: QWidget = field
        if button is not None:
            # Knopf rechts neben dem Feld (STYLE_CHECKLIST „Einstellungen“)
            widget = QWidget()
            row = QHBoxLayout(widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(field, 1)
            row.addWidget(button)
        self.form.row(form, label, widget, param.help, default=default)

    def _folder_button(self, field: QLineEdit, title: str) -> QPushButton:
        """Knopf „Auswählen …“, der einen Ordner in ``field`` einträgt."""
        button = QPushButton("Auswählen …")
        button.setProperty("flat", "true")
        button.clicked.connect(lambda: self._choose_folder(field, title))
        return button

    @staticmethod
    def _combo(items: tuple[str, ...]) -> QComboBox:
        """Auswahlliste."""
        combo = QComboBox()
        combo.addItems(list(items))
        return combo

    @staticmethod
    def _spin(key: Key, suffix: str = "") -> QSpinBox:
        """Ganzzahlfeld mit den Grenzen aus ``config.PARAMS``."""
        param = config.PARAMS[key]
        spin = QSpinBox()
        spin.setRange(
            param.lo if param.lo is not None else 0,
            param.hi if param.hi is not None else 1_000_000,
        )
        spin.setSuffix(suffix)
        return spin

    # ------------------------------------------------------------ Werte
    def _load(self, values: dict[Key, str]) -> None:
        """Trägt Rohwerte (siehe ``config.raw_values``) in die Felder ein."""
        for key, field in self.fields.items():
            _set_field(field, values[key])

    def _collect(self) -> dict[Key, str] | None:
        """Liest und prüft alle Felder; ``None`` (mit Meldung), wenn eines ungültig ist."""
        values: dict[Key, str] = {}
        for (section, key), field in self.fields.items():
            raw = _field_text(field)
            checked = config.validate(section, key, raw)
            if checked is None:
                field.setFocus()
                snackbar(f"Ungültiger Wert: {raw or '(leer)'}")
                return None
            values[(section, key)] = checked
        return values

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt-Signatur)
        """Beim Anzeigen gespeicherte Werte neu laden (Ungespeichertes verfällt) und den
        Dunkelmodus-Haken abgleichen."""
        self.splash.reload()
        self.data_dir.reload()
        self._load(config.raw_values())
        window = get_main_window()
        if window is not None:
            self.dark_cb.blockSignals(True)
            self.dark_cb.setChecked(window.dark_mode)
            self.dark_cb.blockSignals(False)
        super().showEvent(event)

    # ------------------------------------------------------------ Knöpfe
    def _choose_folder(self, field: QLineEdit, title: str) -> None:
        """Ordnerauswahl; beginnt beim eingetragenen Ordner (bzw. dem nächsten
        vorhandenen darüber)."""
        start = Path(field.text().strip() or "~").expanduser()
        while not start.is_dir() and start != start.parent:
            start = start.parent
        folder = QFileDialog.getExistingDirectory(self, title, str(start))
        if folder:
            field.setText(folder)
            snackbar(f"Ordner gewählt: {folder} – mit „Speichern“ übernehmen")

    def _on_dark_toggled(self, checked: bool) -> None:
        """Überträgt den Haken sofort auf das Theme des Hauptfensters."""
        window = get_main_window()
        if window is not None:
            window.set_dark_mode(checked)

    def _on_reset(self) -> None:
        """Gespeicherte Eingaben aller Screens zurücksetzen (Rückfrage im Hauptfenster)."""
        window = get_main_window()
        if window is not None:
            window.reset_settings()

    def _save(self) -> None:
        """„Speichern“: alle Parameter nach config.ini, dann Startfenster und Datenordner."""
        values = self._collect()
        if values is None:
            return
        if not self.splash.save(self):
            return
        config.save(values)
        changed_dir = self.data_dir.save()
        if changed_dir is None:
            return
        snackbar("Einstellungen gespeichert")
        if changed_dir:
            self.data_dir.offer_restart()

    def _restore_defaults(self) -> None:
        """„Standardwerte“: Standards nur ins Formular eintragen."""
        self._load({key: param.default for key, param in config.PARAMS.items()})
        self.splash.restore_default()
        self.data_dir.restore_default()
        snackbar("Standardwerte eingetragen – mit „Speichern“ übernehmen")


# ---------------------------------------------------------------- Feldzugriff
def _field_text(field: _Field) -> str:
    """Wert eines Felds als Rohtext für ``config.validate``."""
    if isinstance(field, QCheckBox):
        return "true" if field.isChecked() else "false"
    if isinstance(field, QSpinBox):
        return str(field.value())
    if isinstance(field, QComboBox):
        return field.currentText().strip()
    return field.text().strip()


def _set_field(field: _Field, raw: str) -> None:
    """Trägt einen Rohwert in ein Feld ein."""
    if isinstance(field, QCheckBox):
        field.setChecked(raw == "true")
    elif isinstance(field, QSpinBox):
        field.setValue(int(raw))
    elif isinstance(field, QComboBox):
        index = field.findText(raw)
        if index >= 0:
            field.setCurrentIndex(index)
    else:
        field.setText(raw)
