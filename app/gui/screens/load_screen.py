"""Screen „Laden“: Adresse eingeben, durchsuchen, Funde auswählen, herunterladen.

Ablauf:

1. Adresse eintippen oder aus der Liste der benutzten Adressen wählen (Datenbank,
   zuletzt benutzte zuerst), „Durchsuchen“ (oder Enter). Die Adresse wird
   normalisiert und in der Datenbank vermerkt – jede genau einmal (/F10/–/F12/).
   Mit „Seiten von … bis …“ werden die Seiten einer Galerie nacheinander durchsucht
   (Parameter ``page=`` bzw. „{page}“ in der Adresse, /F16/).
2. Die Tabelle zeigt alle Funde mit Haken. Schon früher geladene Dateien stehen als
   „schon geladen“ ohne Haken da (/F50/). Die Art-Filter und das Suchfeld blenden
   Zeilen aus. „Alle“/„Keine“ wirken nur auf sichtbare Zeilen. Zeilen lassen sich wie
   in PY_001.01_FileManipulator (``row_actions.marked_delete_button``) markieren – Klick,
   Strg+Klick, Umschalt+Klick, Strg+A, Esc hebt auf – und mit „Markierte entfernen (n)“
   bzw. Entf nach Rückfrage aus der Liste nehmen, einzeln oder viele auf einmal (/F41/).
3. „Herunterladen“ lädt alle angehakten, sichtbaren Zeilen in den Zielordner aus den
   Einstellungen. Fortschritt und Ergebnis stehen in der Spalte „Status“. Ein neuer
   Download leert zuerst die Spalte, „Status löschen (n)“ bzw. Rücktaste leert sie für
   die markierten Zeilen (/F43/).

Solange gesucht oder geladen wird, sind alle Eingaben gesperrt (auch die
Navigationsleiste, ``MainWindow.set_busy``). Frei bleiben „Abbrechen“, „Ordner öffnen“,
das Blättern und Doppelklicks. Jede Tätigkeit meldet sich in der Statuszeile (/B40/).

Doppelklick auf eine Zeile öffnet die Datei-Adresse im Browser.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import config, urls
from app.db.repository import Repository
from app.debug import get_logger
from app.downloader import (
    CANCELLED,
    FAILED,
    LOADED,
    SKIPPED_KNOWN,
    Known,
    Outcome,
    kind_folder,
    target_folder,
)
from app.gui.widgets.common import (
    get_main_window,
    icon,
    panel,
    persist_columns,
    set_status,
    snackbar,
)
from app.jobs import DownloadJob, ScanJob
from app.scanner import KINDS, Found, ScanResult
from app.settings import settings

_STATE = "state.load"
_log = get_logger("load")
_FOUND_ROLE = Qt.ItemDataRole.UserRole
COLUMNS = ["", "Art", "Name", "Größe", "Lizenz", "Adresse", "Status"]
COL_CHECK, COL_KIND, COL_NAME, COL_SIZE, COL_LICENSE, COL_URL, COL_STATUS = range(7)
_SPIN_MAX = 999_999  # Eingabegrenze der Seitenfelder, gekappt wird auf die Einstellung
_MAX_LISTED = 10  # so viele Namen nennt die Rückfrage beim Entfernen
_OK_COLOR = "#2e7d32"
_ERR_COLOR = "#d32f2f"


class LoadScreen(QWidget):
    """Screen „Laden“ (siehe Modul-Docstring)."""

    def __init__(self) -> None:
        """Baut Adresszeile, Filter, Tabelle und Knopfzeile auf."""
        super().__init__()
        self.setObjectName("LoadScreen")
        self.repo: Repository | None = None
        self.scan_job: ScanJob | None = None
        self.download_job: DownloadJob | None = None
        self.result: ScanResult | None = None
        self.page_id: int | None = None
        self._done = 0
        self._stats: dict[str, int] = {}
        self._checkable = True  # Haken der Liste gerade bedienbar

        # -- Adresszeile
        self.url_box = QComboBox()
        self.url_box.setEditable(True)
        self.url_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        line = self.url_box.lineEdit()
        assert line is not None
        line.setPlaceholderText("Adresse der Seite, z. B. https://commons.wikimedia.org/wiki/…")
        line.returnPressed.connect(self._on_scan_clicked)
        self.scan_button = QPushButton("Durchsuchen")
        self.scan_button.clicked.connect(self._on_scan_clicked)
        url_row = _row(self.url_box, self.scan_button, stretch_first=True)

        # -- Seitenbereich (…?page=1 bis n, /F16/)
        self.range_check = QCheckBox("Seiten")
        self.range_check.setToolTip(
            "Mehrere Seiten einer Galerie durchsuchen: Die Seitennummer wird als "
            "Parameter (Standard page=) in die Adresse gesetzt, oder sie ersetzt "
            "„{page}“ in der Adresse."
        )
        self.page_from = QSpinBox()
        self.page_to = QSpinBox()
        for spin in (self.page_from, self.page_to):
            # weiter als die Einstellung, damit zu große Eingaben gemeldet werden können
            spin.setRange(1, _SPIN_MAX)
            spin.valueChanged.connect(self._update_range)
        self.range_check.toggled.connect(self._update_range)
        self.url_box.editTextChanged.connect(lambda _t: self._update_range())
        self.range_hint = QLabel()
        self.range_hint.setObjectName("columnHeader")
        range_row = _row(self.range_check, QLabel("von"), self.page_from, QLabel("bis"),
                         self.page_to, self.range_hint, None)  # fmt: skip

        # -- Filter
        self.kind_checks: dict[str, QCheckBox] = {}
        filter_widgets: list[QWidget] = []
        for kind in KINDS:
            check = QCheckBox(_plural(kind))
            check.setChecked(True)
            check.toggled.connect(self._on_filter_changed)
            self.kind_checks[kind] = check
            filter_widgets.append(check)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter (Name, Adresse, Beschreibung)")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._on_filter_changed)
        self.all_button = _flat("Alle", lambda: self._check_visible(True))
        self.none_button = _flat("Keine", lambda: self._check_visible(False))
        self.remove_button = QPushButton("Markierte entfernen")
        self.remove_button.setIcon(icon("trash-can-outline"))
        self.remove_button.setProperty("flat", "true")
        self.remove_button.setToolTip(
            "Zeilen markieren: Klick, Strg+Klick, Umschalt+Klick, Strg+A. "
            "Entf entfernt die markierten aus der Liste, Esc hebt die Markierung auf."
        )
        self.remove_button.clicked.connect(self._remove_marked)
        self.clear_button = QPushButton("Status löschen")
        self.clear_button.setIcon(icon("eraser"))
        self.clear_button.setProperty("flat", "true")
        self.clear_button.setToolTip(
            "Leert die Spalte „Status“ der markierten Zeilen (auch mit der Rücktaste)."
        )
        self.clear_button.clicked.connect(self._clear_marked_status)
        self.count_label = QLabel()
        self.count_label.setObjectName("columnHeader")
        self.filter_edit.setMinimumWidth(260)
        filter_row = _row(*filter_widgets, self.filter_edit, self.all_button,
                          self.none_button, self.remove_button, self.clear_button, None,
                          self.count_label)  # fmt: skip

        # -- Tabelle
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        # mehrere Zeilen markierbar (Umschalt/Strg/Strg+A), z. B. zum Entfernen in Masse
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.itemDoubleClicked.connect(self._open_in_browser)
        # nur Haken zählen: Statuszellen ändern sich beim Download laufend, jede Änderung
        # löste sonst eine Zählung über alle Zeilen aus (GUI fror ein, Errors.md Nr. 1)
        self.table.itemChanged.connect(
            lambda item: self._update_count() if item.column() == COL_CHECK else None
        )
        # Markieren wie im Dateimanager (wie PY_001.01): Entf entfernt, Esc hebt auf. Fokus
        # nur per Klick, damit Tab die Liste zwischen den Eingabefeldern nicht anspringt.
        self.table.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.table.itemSelectionChanged.connect(self._update_remove)
        self.table.installEventFilter(self)
        self._refill = persist_columns(
            self.table, "found", [34, 120, 240, 90, 110, 400, 160], stretch_col=COL_URL
        )

        # -- Knopfzeile
        self.target_label = QLabel()
        self.target_label.setObjectName("columnHeader")
        folder_button = _flat("Ordner öffnen", self._open_folder)
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setMaximumWidth(260)
        self.progress.hide()
        self.cancel_button = QPushButton("Abbrechen")
        self.cancel_button.setProperty("destructive", "true")
        self.cancel_button.clicked.connect(self._cancel)
        self.cancel_button.hide()
        self.download_button = QPushButton("Herunterladen")
        self.download_button.clicked.connect(self._start_download)
        # Während Suche/Download gesperrt (/F42/), frei bleiben „Abbrechen“, „Ordner öffnen“
        # und das Blättern in der Liste.
        self._inputs: list[QWidget] = [
            self.url_box, self.scan_button, self.range_check, *filter_widgets,
            self.filter_edit, self.all_button, self.none_button,
        ]  # fmt: skip
        button_row = _row(self.target_label, folder_button, None, self.progress,
                          self.cancel_button, self.download_button)  # fmt: skip

        box = QWidget()
        box.setObjectName("plainBox")
        inner = QVBoxLayout(box)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(10)
        inner.addWidget(url_row)
        inner.addWidget(range_row)
        inner.addWidget(filter_row)
        inner.addWidget(self.table, 1)
        inner.addWidget(button_row)
        layout = QVBoxLayout(self)
        layout.addWidget(panel(box))

        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self._focus_url)
        self._restore_settings()
        self._update_buttons()

    # ------------------------------------------------------------ Datenbank
    def attach_repo(self, repo: Repository) -> None:
        """Datenbank übernehmen und die Liste der benutzten Adressen füllen."""
        self.repo = repo
        self._fill_history()

    def _fill_history(self) -> None:
        """Auswahlliste der benutzten Adressen (Eingabe bleibt stehen)."""
        if self.repo is None:
            return
        text = self.url_box.currentText()
        self.url_box.blockSignals(True)
        self.url_box.clear()
        self.url_box.addItems(self.repo.page_urls())
        self.url_box.setEditText(text)
        self.url_box.blockSignals(False)

    def reload(self) -> None:
        """Beim Anzeigen: Zielordner, Adressliste und Seitenbereich auffrischen."""
        self._fill_history()
        self._update_range()
        self._update_target()
        self._refill()

    @property
    def busy(self) -> bool:
        """True, solange gesucht oder geladen wird."""
        return self.scan_job is not None or self.download_job is not None

    # ------------------------------------------------------------ Suche
    def _focus_url(self) -> None:
        """Strg+L: in die Adresszeile."""
        self.url_box.setFocus()
        line = self.url_box.lineEdit()
        if line is not None:
            line.selectAll()

    def _on_scan_clicked(self) -> None:
        """„Durchsuchen“ bzw. Enter in der Adresszeile."""
        self.start_scan(self.url_box.currentText())

    # ------------------------------------------------------------ Seitenbereich
    def _update_range(self) -> None:
        """Grenzen aus den Einstellungen, „bis“ nie unter „von“, Hinweis mit Beispiel."""
        cfg = config.current()
        for spin in (self.page_from, self.page_to):
            if spin.value() > cfg.max_page_number:  # auf die Einstellung kappen und melden
                spin.blockSignals(True)
                spin.setValue(cfg.max_page_number)
                spin.blockSignals(False)
                snackbar(_page_max_text(cfg.max_page_number))
        if self.page_to.value() < self.page_from.value():
            self.page_to.blockSignals(True)
            self.page_to.setValue(self.page_from.value())
            self.page_to.blockSignals(False)
        on = self.range_check.isChecked()
        self.page_from.setEnabled(on and not self.busy)
        self.page_to.setEnabled(on and not self.busy)
        count = self.page_to.value() - self.page_from.value() + 1
        if not on:
            hint = "nur die angegebene Seite"
        elif urls.PAGE_PLACEHOLDER in self.url_box.currentText():
            hint = f"{_n(count, 'Seite', 'Seiten')}, „{{page}}“ wird ersetzt"
        else:
            hint = f"{_n(count, 'Seite', 'Seiten')}, Parameter {cfg.page_param}="
        if on and self.page_to.value() >= cfg.max_page_number:
            hint += f" – {_page_max_text(cfg.max_page_number)}"
        self.range_hint.setText(hint)

    def page_list(self, url: str) -> list[str] | None:
        """Adressen des gewählten Seitenbereichs, ``None`` ohne Seitenbereich."""
        if not self.range_check.isChecked():
            return None
        cfg = config.current()
        return urls.page_urls(url, cfg.page_param, self.page_from.value(), self.page_to.value())

    def start_scan(self, raw_url: str) -> None:
        """Normalisiert die Adresse und startet die Suche im Hintergrund."""
        if self.busy:
            snackbar("Es läuft noch eine Suche bzw. ein Download.")
            return
        url = urls.normalize(raw_url)
        if not url or not urls.is_http(url):
            snackbar("Bitte eine http- oder https-Adresse eingeben.")
            return
        if urls.PAGE_PLACEHOLDER in url and not self.range_check.isChecked():
            snackbar("Die Adresse enthält „{page}“ – bitte einen Seitenbereich wählen.")
            return
        self.url_box.setEditText(url)
        self.table.setRowCount(0)
        self.result = None
        self.page_id = None
        job = ScanJob(url, config.current(), self.page_list(url))
        job.progress.connect(lambda text: set_status(f"Suche: {text}"))
        job.finished.connect(self._on_scan_finished)
        job.failed.connect(self._on_scan_failed)
        self.scan_job = job
        self._update_buttons()
        pages = job.pages
        set_status(
            f"Suche gestartet: {url}"
            + (f" (Seiten {self.page_from.value()} bis {self.page_to.value()})" if pages else "")
        )
        job.start()

    def _on_scan_failed(self, message: str) -> None:
        """Suche gescheitert: Meldung, Adresse trotzdem im Verlauf vermerken."""
        url = self.scan_job.url if self.scan_job else ""
        self.scan_job = None
        if self.repo is not None and url:
            self.page_id = self.repo.record_page(url)
            self._fill_history()
        set_status("")
        snackbar(f"Suche gescheitert: {message}")
        self._update_buttons()

    def _on_scan_finished(self, result: ScanResult) -> None:
        """Funde in die Tabelle, Seite in die Datenbank."""
        self.scan_job = None
        self.result = result
        if self.repo is not None:
            self.page_id = self.repo.record_page(result.start_url, result.title, len(result.items))
            known = self.repo.known_urls()
            self._fill_history()
        else:
            known = set()
        self._fill_table(result.items, known)
        self._update_target()
        found = _n(len(result.items), "Fund", "Funde")
        parts = [f"{found} auf {_n(len(result.pages), 'Seite', 'Seiten')}"]
        if result.skipped_small:
            parts.append(f"{result.skipped_small} zu kleine Bilder ausgelassen")
        if result.errors:
            parts.append(f"{len(result.errors)} Seite(n) nicht abrufbar")
        if result.cancelled:
            parts.append("abgebrochen")
        if result.limits:
            parts.append("Höchstwert erreicht")
        set_status("")
        snackbar("Suche beendet: " + ", ".join(parts))
        self._update_buttons()
        if result.limits:
            QMessageBox.information(self, "Höchstwert erreicht", "\n\n".join(result.limits))

    def _fill_table(self, items: list[Found], known: set[str]) -> None:
        """Eine Zeile je Fund; schon geladene ohne Haken."""
        preselect = config.current().preselect
        self.table.blockSignals(True)
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled
                           | Qt.ItemFlag.ItemIsSelectable)  # fmt: skip
            already = item.url in known
            check.setCheckState(
                Qt.CheckState.Checked if preselect and not already else Qt.CheckState.Unchecked
            )
            check.setData(_FOUND_ROLE, item)
            self.table.setItem(row, COL_CHECK, check)
            via = f" ({item.via})" if item.via != "direkt" else ""
            self.table.setItem(row, COL_KIND, _cell(item.kind + via))
            name = _cell(item.name)
            name.setToolTip(item.text or item.name)
            self.table.setItem(row, COL_NAME, name)
            self.table.setItem(row, COL_SIZE, _cell(item.size_text))
            self.table.setItem(row, COL_LICENSE, _cell(item.license))
            url_cell = _cell(item.url)
            url_cell.setToolTip(f"{item.url}\ngefunden auf {item.page}")
            self.table.setItem(row, COL_URL, url_cell)
            self.table.setItem(row, COL_STATUS, _cell(SKIPPED_KNOWN if already else ""))
        self.table.blockSignals(False)
        self._apply_filter()
        self._refill()

    # ------------------------------------------------------------ Filter/Auswahl
    def _found(self, row: int) -> Found | None:
        """Fund einer Zeile."""
        cell = self.table.item(row, COL_CHECK)
        return None if cell is None else cell.data(_FOUND_ROLE)

    def _apply_filter(self) -> None:
        """Zeilen nach Art und Suchtext ein-/ausblenden."""
        needle = self.filter_edit.text().strip().lower()
        for row in range(self.table.rowCount()):
            item = self._found(row)
            if item is None:
                continue
            visible = self.kind_checks[item.kind].isChecked()
            if visible and needle:
                visible = needle in f"{item.name} {item.url} {item.text}".lower()
            self.table.setRowHidden(row, not visible)
        self._update_count()

    def _on_filter_changed(self) -> None:
        """Filter von Hand geändert: anwenden und melden."""
        self._apply_filter()
        total = self.table.rowCount()
        if total:
            shown = sum(not self.table.isRowHidden(r) for r in range(total))
            snackbar(f"Filter: {shown} von {total} Funden angezeigt")

    def _check_visible(self, checked: bool) -> None:
        """„Alle“/„Keine“: Haken aller sichtbaren Zeilen setzen bzw. entfernen."""
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, COL_CHECK)
            if cell is not None and not self.table.isRowHidden(row):
                cell.setCheckState(state)
        self.table.blockSignals(False)
        self._update_count()
        count = len(self.selected_rows())
        snackbar(f"{_n(count, 'Datei', 'Dateien')} ausgewählt" if checked
                 else "Haken der angezeigten Zeilen entfernt")  # fmt: skip

    def selected_rows(self) -> list[int]:
        """Angehakte, sichtbare Zeilen."""
        rows = []
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, COL_CHECK)
            if (
                cell is not None
                and not self.table.isRowHidden(row)
                and cell.checkState() == Qt.CheckState.Checked
            ):
                rows.append(row)
        return rows

    def _update_count(self) -> None:
        """„12 von 40 ausgewählt“ und Zustand der Knöpfe."""
        total = self.table.rowCount()
        shown = sum(not self.table.isRowHidden(r) for r in range(total))
        self.count_label.setText(
            f"{len(self.selected_rows())} ausgewählt, {shown} von {total} angezeigt"
            if total
            else ""
        )
        self._update_buttons()

    def _update_buttons(self) -> None:
        """Knöpfe je nach Zustand freigeben."""
        busy = self.busy
        for widget in self._inputs:
            widget.setEnabled(not busy)
        on = self.range_check.isChecked()
        self.page_from.setEnabled(on and not busy)
        self.page_to.setEnabled(on and not busy)
        self.download_button.setEnabled(not busy and bool(self.selected_rows()))
        self.cancel_button.setVisible(busy)
        self.cancel_button.setEnabled(True)
        if self._checkable == busy:  # nur beim Wechsel, die Schleife geht über alle Zeilen
            self._set_checkable(not busy)
        self._update_remove()
        window = get_main_window()
        if window is not None:
            window.set_busy(busy, self._activity())

    def _activity(self) -> str:
        """Text der festen Anzeige rechts in der Statusleiste."""
        if self.scan_job is not None:
            return "Suche läuft …"
        if self.download_job is not None:
            return f"Download {self._done} von {len(self.download_job.items)}"
        return "Bereit"

    def _update_remove(self) -> None:
        """„Markierte entfernen (n)“ und „Status löschen (n)“: Anzahl im Text, nur mit
        Markierung und nicht während Suche/Download."""
        count = len(self._marked_rows())
        suffix = f" ({count})" if count else ""
        self.remove_button.setText(f"Markierte entfernen{suffix}")
        self.remove_button.setEnabled(not self.busy and count > 0)
        self.clear_button.setText(f"Status löschen{suffix}")
        self.clear_button.setEnabled(not self.busy and count > 0)

    def _marked_rows(self) -> list[int]:
        """Markierte Zeilen in Listenreihenfolge."""
        return sorted({i.row() for i in self.table.selectionModel().selectedRows()})

    def _set_checkable(self, on: bool) -> None:
        """Haken der Liste freigeben bzw. sperren (gesperrt grau, Zeilen bleiben
        auswählbar)."""
        self._checkable = on
        flags = Qt.ItemFlag.ItemIsSelectable
        if on:
            flags |= Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, COL_CHECK)
            if cell is not None and cell.flags() != flags:
                cell.setFlags(flags)
        self.table.blockSignals(False)

    def _update_target(self) -> None:
        """Zielordner anzeigen, die Ordner je Art (/F45/) im Tooltip."""
        cfg = config.current()
        self.target_label.setText(f"Ziel: {cfg.target_dir}")
        page = self.result.start_url if self.result else ""
        lines = [
            f"{_plural(kind)}: {target_folder(cfg, page, kind) if page else kind_folder(cfg, kind)}"
            for kind in KINDS
        ]
        self.target_label.setToolTip("\n".join(lines))

    # ------------------------------------------------------------ Entfernen
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Fundliste: Entf entfernt die markierten Zeilen, Esc hebt die Markierung auf
        (wie ``_ResultsListView.keyPressEvent`` in PY_001.01)."""
        if (
            watched is self.table
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
            and self.table.selectionModel().hasSelection()
        ):
            if event.key() == Qt.Key.Key_Delete:
                self._remove_marked()
                return True
            if event.key() == Qt.Key.Key_Backspace:
                self._clear_marked_status()
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.table.clearSelection()
                return True
        return super().eventFilter(watched, event)

    def _remove_marked(self) -> None:
        """Fragt einmal für alle markierten Zeilen nach und nimmt sie aus der Liste
        (wie ``delete_marked_rows`` in PY_001.01). Dateien und Verlauf bleiben unberührt."""
        rows = self._marked_rows()
        if self.busy:
            return
        if not rows:
            snackbar("Nichts markiert.")
            return
        names = [f.name for r in rows if (f := self._found(r)) is not None]
        listed = "\n".join(names[:_MAX_LISTED])
        if len(names) > _MAX_LISTED:
            listed += f"\n… und {len(names) - _MAX_LISTED} weitere"
        answer = QMessageBox.warning(
            self,
            "Wirklich entfernen?",
            f"{_entries(len(rows))} aus der Liste entfernen?\n\n{listed}\n\n"
            "Die Dateien selbst und der Verlauf bleiben unberührt.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            snackbar("Entfernen abgebrochen")
            return
        self.remove_rows(rows)

    def remove_rows(self, rows: list[int]) -> None:
        """Zeilen aus der Fundliste nehmen (/F41/). Nicht während Suche/Download, die
        Jobs kennen die Zeilennummern."""
        if self.busy or not rows:
            return
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)
        self.table.blockSignals(False)
        self.table.setUpdatesEnabled(True)
        self._update_count()
        self._update_remove()
        snackbar(
            f"{_entries(len(rows))} aus der Liste entfernt, {self.table.rowCount()} verbleiben"
        )

    def _clear_marked_status(self) -> None:
        """Spalte „Status“ der markierten Zeilen leeren (/F43/), ohne Rückfrage, weil
        nur die Anzeige betroffen ist."""
        rows = self._marked_rows()
        if self.busy or not rows:
            return
        self.clear_status(rows)
        snackbar(f"Status von {_entries(len(rows))} gelöscht")

    def clear_status(self, rows: list[int] | None = None) -> None:
        """Statuszellen leeren, ohne ``rows`` alle (vor einem neuen Download)."""
        self.table.setUpdatesEnabled(False)
        for row in range(self.table.rowCount()) if rows is None else rows:
            self._set_status(row, "")
        self.table.setUpdatesEnabled(True)

    # ------------------------------------------------------------ Download
    def _start_download(self) -> None:
        """Angehakte Zeilen im Hintergrund herunterladen."""
        rows = self.selected_rows()
        if self.busy or not rows:
            return
        items = [(row, f) for row in rows if (f := self._found(row)) is not None]
        known = Known()
        if self.repo is not None:
            known.urls = self.repo.known_urls()
            known.hashes = self.repo.known_hashes()
        job = DownloadJob(items, config.current(), known)
        job.item_progress.connect(self._on_item_progress)
        job.item_done.connect(self._on_item_done)
        job.finished.connect(self._on_download_finished)
        self.download_job = job
        self._done = 0
        self._stats = {}
        self.progress.setRange(0, len(items))
        self.progress.setValue(0)
        self.progress.setFormat(f"%v von {len(items)}")
        self.progress.show()
        self.clear_status()  # Ergebnisse früherer Läufe nicht stehen lassen
        for row, _item in items:
            self._set_status(row, "wartet …")
        self._update_buttons()
        target = self.target_label.text().removeprefix("Ziel: ")
        set_status(f"Download gestartet: {_n(len(items), 'Datei', 'Dateien')} nach {target}")
        job.start()

    def _set_status(self, row: int, text: str, color: str | None = None) -> None:
        """Statuszelle einer Zeile setzen."""
        cell = self.table.item(row, COL_STATUS)
        if cell is None:
            return
        cell.setText(text)
        cell.setToolTip(text)
        if color:
            cell.setForeground(QColor(color))
        elif cell.data(Qt.ItemDataRole.ForegroundRole) is not None:
            cell.setData(Qt.ItemDataRole.ForegroundRole, None)  # Rot/Grün eines früheren Laufs

    def _on_item_progress(self, row: int, text: str) -> None:
        """Fortschritt einer Datei."""
        self._set_status(row, text)

    def _on_item_done(self, row: int, outcome: Outcome) -> None:
        """Ergebnis einer Datei: Status, Haken weg, bei Erfolg in die Datenbank."""
        self._done += 1
        self.progress.setValue(self._done)
        self._stats[outcome.status] = self._stats.get(outcome.status, 0) + 1
        color = _OK_COLOR if outcome.status == LOADED else (
            _ERR_COLOR if outcome.status == FAILED else None
        )  # fmt: skip
        self._set_status(row, outcome.text, color)
        item = self._found(row)
        if self.download_job is not None:
            window = get_main_window()
            if window is not None:
                window.set_busy(True, self._activity())
            name = outcome.path.name if outcome.path else (item.name if item else "")
            if not self.download_job.cancel.is_set():
                set_status(
                    f"Download: {self._done} von {len(self.download_job.items)} fertig "
                    f"({self._summary()}), zuletzt {name}: {outcome.text}"
                )
        if outcome.status == LOADED and outcome.path is not None and item is not None:
            if self.repo is not None:
                self.repo.record_download(
                    item.url, self.page_id, item.kind, str(outcome.path), outcome.size,
                    outcome.sha256,
                )  # fmt: skip
            name = self.table.item(row, COL_NAME)
            if name is not None:
                name.setText(outcome.path.name)
                name.setData(Qt.ItemDataRole.UserRole, str(outcome.path))
        if outcome.status not in (FAILED, CANCELLED):
            cell = self.table.item(row, COL_CHECK)
            if cell is not None:
                self.table.blockSignals(True)
                cell.setCheckState(Qt.CheckState.Unchecked)
                self.table.blockSignals(False)

    def _on_download_finished(self, cancelled: bool) -> None:
        """Alle Downloads fertig: Zusammenfassung."""
        self.download_job = None
        self.progress.hide()
        set_status("")
        snackbar(
            ("Download abgebrochen: " if cancelled else "Download beendet: ")
            + (self._summary() or "nichts geladen")
        )
        self._update_count()

    def _summary(self) -> str:
        """„3 geladen, 1 Fehler“ aus den bisherigen Ergebnissen."""
        return ", ".join(f"{n} {status}" for status, n in sorted(self._stats.items()))

    def _cancel(self) -> None:
        """Laufende Suche bzw. laufende Downloads abbrechen."""
        if self.scan_job is not None:
            self.scan_job.cancel.set()
            set_status("Suche wird abgebrochen …")
        if self.download_job is not None:
            self.download_job.cancel.set()
            set_status("Download wird abgebrochen, laufende Dateien werden verworfen …")
        self.cancel_button.setEnabled(False)

    def shutdown(self) -> None:
        """Beim Beenden: abbrechen und kurz auf die Download-Threads warten (damit keine
        halbe Datei liegen bleibt)."""
        self._cancel()
        if self.download_job is not None:
            self.download_job.wait(5)

    # ------------------------------------------------------------ Öffnen
    def _open_in_browser(self, cell: QTableWidgetItem) -> None:
        """Doppelklick: geladene Datei öffnen, sonst die Adresse im Browser."""
        name = self.table.item(cell.row(), COL_NAME)
        path = name.data(Qt.ItemDataRole.UserRole) if name is not None else None
        if path and Path(path).exists():
            snackbar(f"Öffne Datei {Path(path).name}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            return
        item = self._found(cell.row())
        if item is not None:
            snackbar(f"Öffne im Browser: {item.url}")
            QDesktopServices.openUrl(QUrl(item.url))

    def _open_folder(self) -> None:
        """Zielordner im Dateimanager öffnen (wird bei Bedarf angelegt)."""
        folder = config.current().target_dir
        folder.mkdir(parents=True, exist_ok=True)
        snackbar(f"Öffne Ordner {folder}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # ------------------------------------------------------------ Persistenz
    def persist_settings(self) -> None:
        """Letzte Adresse, Filter nach state.ini (MainWindow ruft dies beim Schliessen)."""
        settings.set(_STATE, "url", self.url_box.currentText())
        settings.set(_STATE, "filter", self.filter_edit.text())
        settings.set(_STATE, "seiten", self.range_check.isChecked())
        settings.set(_STATE, "seite_von", self.page_from.value())
        settings.set(_STATE, "seite_bis", self.page_to.value())
        for kind, check in self.kind_checks.items():
            settings.set(_STATE, f"art_{kind.lower()}", check.isChecked())

    def _restore_settings(self) -> None:
        """Letzte Adresse und Filter aus state.ini."""
        self.url_box.setEditText(settings.get(_STATE, "url"))
        self.filter_edit.setText(settings.get(_STATE, "filter"))
        self.range_check.setChecked(settings.get_bool(_STATE, "seiten"))
        self.page_from.setValue(settings.get_int(_STATE, "seite_von", 1))
        self.page_to.setValue(settings.get_int(_STATE, "seite_bis", 1))
        self._update_range()
        for kind, check in self.kind_checks.items():
            check.setChecked(settings.get_bool(_STATE, f"art_{kind.lower()}", True))
        self._update_target()


# ---------------------------------------------------------------- Helfer
def _page_max_text(number: int) -> str:
    """Hinweis, dass die höchste wählbare Seitennummer erreicht ist."""
    return f"höchste Seitennummer {number} erreicht (Einstellung „Suche → Höchste Seitennummer“)"


def _entries(count: int) -> str:
    """„1 Eintrag“ bzw. „n Einträge“ (wie PY_001.01)."""
    return f"{count} Eintrag" if count == 1 else f"{count} Einträge"


def _cell(text: str) -> QTableWidgetItem:
    """Nicht bearbeitbare Tabellenzelle."""
    cell = QTableWidgetItem(text)
    cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return cell


def _n(count: int, one: str, many: str) -> str:
    """„1 Seite“, „3 Seiten“."""
    return f"{count} {one if count == 1 else many}"


def _plural(kind: str) -> str:
    """Beschriftung der Art-Filter."""
    return {"Bild": "Bilder", "Video": "Videos", "Audio": "Audio", "Stream": "Streams"}[kind]


def _flat(text: str, slot: Callable[[], None]) -> QPushButton:
    """Flacher Knopf."""
    button = QPushButton(text)
    button.setProperty("flat", "true")
    button.clicked.connect(slot)
    return button


def _row(*widgets: QWidget | None, stretch_first: bool = False) -> QWidget:
    """Durchsichtige Zeile aus Widgets; ``None`` steht für einen dehnbaren Abstand,
    mit ``stretch_first`` wächst das erste Widget."""
    box = QWidget()
    box.setObjectName("plainBox")
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    for index, widget in enumerate(widgets):
        if widget is None:
            layout.addStretch(1)
        else:
            layout.addWidget(widget, 1 if stretch_first and index == 0 else 0)
    return box
