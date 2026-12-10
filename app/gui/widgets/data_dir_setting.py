"""Gruppe „Datenordner“ im Screen „Einstellungen“ – in allen MWG-Projekten gleich
(siehe app/dataspace.py und STYLE_CHECKLIST.md „Daten“):

* Feld mit dem Datenordner (``~`` = Home-Verzeichnis), „…“ zur Ordnerwahl und
  „Ordner öffnen“; darunter der geöffnete Ordner, was nach einem Neustart gilt und
  der Standard ``~/Dataspace/<Projektname>``;
* ``save`` (aus dem „Speichern“ des Screens): liegen am neuen Ort schon Daten,
  werden sie nach Rückfrage verwendet; sonst „Daten kopieren“ (mit Fortschritt,
  der alte Ordner bleibt unverändert), „Leer beginnen“ oder „Abbrechen“. Gemerkt
  wird der Ort in der Zeigerdatei (``dataspace.set_data_dir``), er gilt nach einem
  Neustart – ``offer_restart`` bietet ihn an. Nach einer Kopie startet die App
  sofort neu (ohne „Später“): sonst landeten Änderungen bis zum Neustart noch im
  alten Ordner und fehlten in der Kopie;
* ``restore_default`` trägt den Standard nur ins Formular ein.

Hooks für Projekte mit Nebenprozessen (PVR-Backend): ``before_copy`` (z. B. Dienst
stoppen; ``False`` = abbrechen) und ``after_save`` (z. B. Dienst neu starten).

Einbau in einen Screen mit ``SettingsForm``::

    self.data_dir = DataDirSetting(self)
    self.data_dir.add_to(self.form)        # vor gespeicherte_eingaben()/finish()
    # in _save:             changed = self.data_dir.save(); … self.data_dir.offer_restart()
    # in _restore_defaults: self.data_dir.restore_default()
    # in reload/showEvent:  self.data_dir.reload()

Projektunabhängig (nur PySide6 und app.dataspace) – dieselbe Datei liegt in jedem
Projekt unter ``app/gui/widgets/data_dir_setting.py``.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QToolButton,
    QWidget,
)

from app import dataspace


class _Form(Protocol):
    """Was ``add_to`` von ``SettingsForm`` (app/gui/widgets/settings_form.py) braucht –
    als Protokoll, damit die Datei auch in Projekten ohne SettingsForm passt."""

    def section(self, title: str, note: str = "") -> Any: ...  # noqa: D102

    def row(  # noqa: D102
        self, form: Any, label: str, field: QWidget, help_text: str = "", default: object = None
    ) -> QLabel: ...


HELP = (
    "Ordner für config.ini, state.ini und Datenbanken, außerhalb der "
    "Entwicklungsumgebung; ~ = Home-Verzeichnis. Ein neuer Ort gilt nach einem "
    "Neustart der App."
)


class DataDirSetting:
    """Feld, Hinweis und Ablauf der Gruppe „Datenordner“ (siehe Modul-Docstring)."""

    def __init__(
        self,
        parent: QWidget,
        *,
        enabled: bool = True,
        disabled_note: str = "",
        before_copy: Callable[[], bool] | None = None,
        after_save: Callable[[], None] | None = None,
    ) -> None:
        """Baut das Feld; ``enabled=False`` zeigt den Ort nur an (``disabled_note``
        erklärt, warum)."""
        self.parent = parent
        self.enabled = enabled
        self.disabled_note = disabled_note
        self.before_copy = before_copy
        self.after_save = after_save
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(dataspace.display_text(dataspace.default_data_dir()))
        self.edit.setToolTip(HELP)
        self.edit.textChanged.connect(self._update_hint)
        browse = QToolButton()
        browse.setText("…")
        browse.setToolTip("Datenordner auswählen …")
        browse.clicked.connect(self._browse)
        open_dir = QPushButton("Ordner öffnen")
        open_dir.setToolTip("Den geöffneten Datenordner im Dateimanager zeigen")
        open_dir.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(dataspace.DATA_DIR)))
        )
        self.field = QWidget()
        row = QHBoxLayout(self.field)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        row.addWidget(self.edit, 1)
        row.addWidget(browse)
        row.addWidget(open_dir)
        self.edit.setEnabled(enabled)
        browse.setEnabled(enabled)
        self.hint: QLabel | None = None
        self.copied = False  # zuletzt gespeichert mit Kopie -> sofort neu starten
        self.reload()

    # ------------------------------------------------------------------ Aufbau
    def add_to(self, form: _Form) -> None:
        """Hängt die Gruppe „Datenordner“ an ein ``SettingsForm`` an."""
        self.attach_hint(form.row(form.section("Datenordner"), "Ordner", self.field, HELP))

    def attach_hint(self, hint: QLabel) -> None:
        """Hinweis-Label unter dem Feld (in Screens ohne ``SettingsForm``)."""
        self.hint = hint
        hint.setWordWrap(True)
        self._update_hint()

    # ------------------------------------------------------------------ Werte
    def reload(self) -> None:
        """Gespeicherten Ort ins Feld (nicht gespeicherte Änderungen verfallen)."""
        self.edit.setText(dataspace.display_text(dataspace.configured_data_dir()))

    def restore_default(self) -> None:
        """„Standardwerte“: Standardordner nur ins Formular eintragen."""
        if self.enabled:
            self.edit.setText(dataspace.display_text(dataspace.default_data_dir()))

    def target(self) -> Path:
        """Eingetragener Ort als absoluter Pfad."""
        return dataspace.resolve(self.edit.text())

    def _browse(self) -> None:
        """„…“: Ordner wählen und ins Feld eintragen."""
        start = self.target() if self.target().is_dir() else dataspace.DATA_DIR
        path = QFileDialog.getExistingDirectory(self.parent, "Datenordner wählen", str(start))
        if path:
            self.edit.setText(dataspace.display_text(Path(path)))

    def _update_hint(self) -> None:
        """Hinweis: geöffneter Ordner und was nach Speichern/Neustart gilt."""
        if self.hint is None:
            return
        opened = dataspace.DATA_DIR
        target = self.target()
        status = f"Geöffnet: {opened}"
        if not self.enabled:
            status += f"\n{self.disabled_note}" if self.disabled_note else ""
        elif target != opened.resolve():
            if target == dataspace.configured_data_dir():
                status += f"\n⚠ Gespeichert, gilt nach dem Neustart: {target}"
            elif dataspace.has_data(target):
                status += f"\nDort liegen schon Daten – nach Speichern und Neustart: {target}"
            else:
                status += f"\nNeuer Ort (Rückfrage beim Speichern: kopieren oder leer): {target}"
        standard = dataspace.display_text(dataspace.default_data_dir())
        self.hint.setText(f"{status}\n{HELP} (Standard: {standard})")
        self.hint.setVisible(True)

    # ------------------------------------------------------------------ Speichern
    def save(self) -> bool | None:
        """Übernimmt den eingetragenen Ort. ``True`` = geändert (Neustart nötig),
        ``False`` = unverändert, ``None`` = abgebrochen oder Fehler (Meldung kam)."""
        if not self.enabled:
            return False
        target = self.target()
        self.edit.setText(dataspace.display_text(target))
        if target == dataspace.configured_data_dir():
            return False
        if target != dataspace.DATA_DIR.resolve():
            if dataspace.has_data(target):
                if not self._confirm_existing(target):
                    return None
            else:
                choice = self._ask_copy(target)
                if choice is None:
                    return None
                if choice and not self._copy(target):
                    return None
                self.copied = bool(choice)
        try:
            dataspace.set_data_dir(target)
        except OSError as exc:
            QMessageBox.warning(
                self.parent, "Nicht gespeichert", f"Zeigerdatei nicht geschrieben:\n{exc}"
            )
            return None
        self._update_hint()
        if self.after_save is not None:
            self.after_save()
        return True

    def _confirm_existing(self, target: Path) -> bool:
        """Rückfrage, ob vorhandene Daten am neuen Ort verwendet werden sollen."""
        box = QMessageBox(
            QMessageBox.Icon.Question,
            "Datenordner",
            f"Unter\n{target}\nliegen schon Daten.\n\nDiese nach dem Neustart verwenden? "
            "Die bisherigen Daten bleiben unverändert, wo sie sind.",
            parent=self.parent,
        )
        use = box.addButton("Verwenden", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is use

    def _ask_copy(self, target: Path) -> bool | None:
        """Leerer Ort: ``True`` = Daten kopieren, ``False`` = leer beginnen,
        ``None`` = abbrechen."""
        box = QMessageBox(
            QMessageBox.Icon.Question,
            "Datenordner",
            f"Unter\n{target}\nliegen noch keine Daten.\n\nDie Daten aus\n"
            f"{dataspace.DATA_DIR}\ndorthin kopieren (der bisherige Ordner bleibt "
            "unverändert) oder nach dem Neustart leer beginnen?",
            parent=self.parent,
        )
        copy = box.addButton("Daten kopieren", QMessageBox.ButtonRole.AcceptRole)
        empty = box.addButton("Leer beginnen", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(copy)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        return True if clicked is copy else False if clicked is empty else None

    def _copy(self, target: Path) -> bool:
        """Kopiert den geöffneten Datenordner mit Fortschrittsanzeige nach ``target``."""
        if self.before_copy is not None and not self.before_copy():
            return False
        dialog = QProgressDialog("Daten werden kopiert …", "Abbrechen", 0, 100, self.parent)
        dialog.setWindowTitle("Datenordner")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(300)

        def progress(done: int, total: int, file: Path) -> bool:
            dialog.setMaximum(max(total, 1))
            dialog.setValue(done)
            dialog.setLabelText(f"{done} von {total} Dateien\n{file.name}")
            QApplication.processEvents()
            return not dialog.wasCanceled()

        try:
            dataspace.copy_data(dataspace.DATA_DIR, target, progress)
        except Exception as exc:  # noqa: BLE001 – jede Ursache melden (OSError, Abbruch …)
            dialog.close()
            QMessageBox.warning(
                self.parent,
                "Nicht kopiert",
                f"Die Daten wurden nicht vollständig kopiert:\n{exc}\n\nDer Datenordner "
                "bleibt unverändert; Teilkopien am neuen Ort bitte von Hand löschen.",
            )
            return False
        dialog.close()
        return True

    def offer_restart(self) -> None:
        """Nach geändertem Ort: „Jetzt neu starten“ (öffnet ihn) oder „Später“; nach
        einer Kopie nur „Jetzt neu starten“ (siehe Modul-Docstring)."""
        if self.copied:
            self.copied = False
            QMessageBox.information(
                self.parent,
                "Neustart",
                "Die Daten sind kopiert. Die App startet jetzt neu und arbeitet dann im "
                "neuen Datenordner – der bisherige bleibt unverändert erhalten.",
            )
            restart_app()
            return
        box = QMessageBox(
            QMessageBox.Icon.Question,
            "Neustart",
            "Der neue Datenordner gilt nach einem Neustart. Jetzt neu starten?",
            parent=self.parent,
        )
        now = box.addButton("Jetzt neu starten", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Später", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is now:
            restart_app()


def restart_app() -> None:
    """Schließt das Hauptfenster (speichert wie beim normalen Beenden) und startet die
    App neu – nur, wenn das Fenster wirklich zugeht."""
    windows = [
        w for w in QApplication.topLevelWidgets() if isinstance(w, QMainWindow) and w.isVisible()
    ]
    if not windows or not windows[0].close():
        return
    if getattr(sys, "frozen", False):
        QProcess.startDetached(sys.executable, sys.argv[1:])
    else:
        QProcess.startDetached(sys.executable, [str(Path(sys.argv[0]).resolve()), *sys.argv[1:]])
