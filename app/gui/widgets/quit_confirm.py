"""Rückfrage vor dem Beenden – in allen MWG-Projekten gleich (siehe
STYLE_CHECKLIST.md „Struktur“).

Nur ein Schließen **von Hand** fragt nach: Klick auf das X der Titelleiste,
Alt+F4 oder das Fenstermenü – Qt liefert das als *spontanes* ``QCloseEvent``.
Ein ``close()`` aus dem Programm selbst (z. B. Neustart nach einem Wechsel des
Datenordners, ``data_dir_setting.restart_app``, oder Tests) schließt ohne
Rückfrage, sonst hinge dieser Ablauf an einem Dialog.

Einbau als erste Zeile in ``MainWindow.closeEvent`` (vor dem Speichern)::

    if not confirm_quit(self, event):
        return

``detail`` ergänzt bei Bedarf einen Hinweis (PVR: der Backend-Service läuft weiter).

Projektunabhängig (nur PySide6) – dieselbe Datei liegt in jedem Projekt unter
``app/gui/widgets/quit_confirm.py``.
"""

from __future__ import annotations

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMessageBox, QWidget


def confirm_quit(window: QWidget, event: QCloseEvent, detail: str = "") -> bool:
    """Fragt bei einem Schließen von Hand, ob das Programm wirklich beendet werden
    soll. ``True`` = beenden; bei „Abbrechen“ wird ``event`` ignoriert und ``False``
    geliefert. Ein Schließen aus dem Programm (nicht spontan) geht ohne Rückfrage durch."""
    if not event.spontaneous():
        return True
    box = QMessageBox(window)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("Beenden")
    box.setText("Soll das Programm wirklich beendet werden?")
    if detail:
        box.setInformativeText(detail)
    quit_button = box.addButton("Beenden", QMessageBox.ButtonRole.AcceptRole)
    cancel_button = box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(quit_button)
    box.setEscapeButton(cancel_button)
    box.exec()
    if box.clickedButton() is quit_button:
        return True
    event.ignore()
    return False
