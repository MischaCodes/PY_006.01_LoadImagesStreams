"""Screen „Verlauf“: alle benutzten Seiten-Adressen aus der Datenbank (/F14/).

Oben die Seiten (jede Adresse genau einmal, zuletzt benutzte zuerst) mit Titel,
erster und letzter Suche, Anzahl der Suchen, Funden und geladenen Dateien. Unten die
von der markierten Seite geladenen Dateien.

* „Erneut durchsuchen“ (oder Doppelklick auf eine Seite) wechselt zum Screen
  „Laden“ und startet die Suche.
* „Im Browser öffnen“ zeigt die Seite im Standardbrowser.
* „Aus dem Verlauf löschen …“ entfernt die markierten Seiten. Die geladenen Dateien
  bleiben in der Datenbank, damit sie weiter als Duplikat erkannt werden.
* Die Dateien zeigt der Screen als Liste oder als Vorschaubilder (Knopf rechts über
  der Liste, gemerkt in state.ini, /F15/). Doppelklick bzw. Enter öffnet eine Datei mit
  dem Standardprogramm.
* „Umbenennen …“ (F2) benennt die markierte Datei auf der Platte und in der Datenbank
  um. „Löschen …“ (Entf) legt die markierten Dateien nach Rückfrage in den Papierkorb
  und nimmt sie aus der Datenbank, eine spätere Suche bietet sie wieder an (/F17/).
  Markieren wie im Screen „Laden“ (Strg/Umschalt/Strg+A, Esc hebt auf).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QFile, QObject, QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QKeyEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import config
from app.db.repository import DownloadRow, PageRow, Repository
from app.gui.widgets.common import (
    column_header,
    get_main_window,
    icon,
    panel,
    persist_columns,
    snackbar,
)
from app.gui.widgets.thumbnails import THUMB_SIZE, ThumbnailLoader
from app.settings import settings

_ID_ROLE = Qt.ItemDataRole.UserRole
_SORT_ROLE = Qt.ItemDataRole.UserRole + 1
_STATE = "state.history"
_LIST, _THUMBS = "liste", "vorschau"
_MAX_LISTED = 10  # so viele Namen nennt die Rückfrage beim Löschen
_KIND_ICONS = {"Bild": "image-outline", "Video": "movie-outline", "Audio": "music-note",
               "Stream": "play-network-outline"}  # fmt: skip


class _Item(QTableWidgetItem):
    """Tabellenzelle mit eigenem Sortierschlüssel (Zeit, Zahlen statt Text)."""

    def __init__(self, text: str, key: object = None) -> None:
        """Zelle mit Anzeigetext und Sortierschlüssel, nicht bearbeitbar."""
        super().__init__(text)
        self.setFlags(self.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.setData(_SORT_ROLE, text if key is None else key)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        """Vergleicht die Sortierschlüssel."""
        mine, theirs = self.data(_SORT_ROLE), other.data(_SORT_ROLE)
        try:
            return mine < theirs
        except TypeError:
            return str(mine) < str(theirs)


def local_time(iso: str) -> str:
    """UTC-Zeitpunkt aus der Datenbank als lokale Zeit „2026-12-01 18:40“."""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso


def size_text(size: int) -> str:
    """Bytes lesbar („1.2 MB“)."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _table(headers: list[str]) -> QTableWidget:
    """Nur lesbare, sortierbare Tabelle mit Zeilenauswahl."""
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    table.setSortingEnabled(True)
    return table


class HistoryScreen(QWidget):
    """Screen „Verlauf“ (siehe Modul-Docstring)."""

    def __init__(self) -> None:
        """Baut Seiten- und Dateitabelle samt Knopfzeile auf."""
        super().__init__()
        self.setObjectName("HistoryScreen")
        self.repo: Repository | None = None

        self.pages = _table(["Titel", "Adresse", "Zuerst", "Zuletzt", "Suchen", "Funde", "Geladen"])
        self.pages.itemSelectionChanged.connect(self._on_page_selected)
        self.pages.itemDoubleClicked.connect(lambda *_: self._search_again())
        self._refill_pages = persist_columns(
            self.pages, "history", [220, 420, 130, 130, 70, 70, 70], stretch_col=1
        )

        self._downloads: dict[int, DownloadRow] = {}
        self.files = _table(["Datei", "Art", "Größe", "Geladen", "Adresse"])
        self.files.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.files.itemDoubleClicked.connect(lambda *_: self._open_files())
        self._refill_files = persist_columns(
            self.files, "history_files", [260, 70, 90, 130, 400], stretch_col=4
        )
        self.thumbs = QListWidget()
        self.thumbs.setViewMode(QListView.ViewMode.IconMode)
        self.thumbs.setIconSize(QSize(THUMB_SIZE, THUMB_SIZE))
        self.thumbs.setGridSize(QSize(THUMB_SIZE + 30, THUMB_SIZE + 44))
        self.thumbs.setResizeMode(QListView.ResizeMode.Adjust)
        self.thumbs.setMovement(QListView.Movement.Static)
        self.thumbs.setUniformItemSizes(True)
        self.thumbs.setWordWrap(True)
        self.thumbs.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.thumbs.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.thumbs.itemDoubleClicked.connect(lambda *_: self._open_files())
        self.loader = ThumbnailLoader()
        self.loader.ready.connect(self._on_thumbnail)
        self.file_views = QStackedWidget()
        self.file_views.addWidget(self.files)
        self.file_views.addWidget(self.thumbs)
        for view in (self.files, self.thumbs):
            view.itemSelectionChanged.connect(self._update_file_buttons)
            view.installEventFilter(self)

        self.view_button = QPushButton()
        self.view_button.setProperty("flat", "true")
        self.view_button.clicked.connect(self._toggle_view)
        self.rename_button = QPushButton("Umbenennen …")
        self.rename_button.setIcon(icon("rename-outline"))
        self.rename_button.setProperty("flat", "true")
        self.rename_button.setToolTip("Markierte Datei umbenennen (F2)")
        self.rename_button.clicked.connect(self._rename_file)
        self.delete_files_button = QPushButton("Löschen …")
        self.delete_files_button.setIcon(icon("trash-can-outline"))
        self.delete_files_button.setProperty("flat", "true")
        self.delete_files_button.setToolTip(
            "Markierte Dateien in den Papierkorb legen (Entf). Markieren: Klick, Strg+Klick, "
            "Umschalt+Klick, Strg+A, Esc hebt auf."
        )
        self.delete_files_button.clicked.connect(self._delete_files)

        self.again_button = QPushButton("Erneut durchsuchen")
        self.again_button.clicked.connect(self._search_again)
        self.browser_button = QPushButton("Im Browser öffnen")
        self.browser_button.setProperty("flat", "true")
        self.browser_button.clicked.connect(self._open_page)
        self.delete_button = QPushButton("Aus dem Verlauf löschen …")
        self.delete_button.setProperty("destructive", "true")
        self.delete_button.clicked.connect(self._delete)
        self.summary = QLabel()
        self.summary.setObjectName("columnHeader")
        buttons = QWidget()
        buttons.setObjectName("plainBox")
        row = QHBoxLayout(buttons)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.again_button)
        row.addWidget(self.browser_button)
        row.addStretch(1)
        row.addWidget(self.summary)
        row.addStretch(1)
        row.addWidget(self.delete_button)

        top = QWidget()
        top.setObjectName("plainBox")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addWidget(column_header("Benutzte Seiten"))
        top_layout.addWidget(self.pages, 1)
        bottom = QWidget()
        bottom.setObjectName("plainBox")
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        files_head = QWidget()
        files_head.setObjectName("plainBox")
        head_row = QHBoxLayout(files_head)
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.addWidget(column_header("Von dieser Seite geladene Dateien"))
        head_row.addStretch(1)
        for button in (self.rename_button, self.delete_files_button, self.view_button):
            head_row.addWidget(button)
        bottom_layout.addWidget(files_head)
        bottom_layout.addWidget(self.file_views, 1)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(top)
        splitter.addWidget(bottom)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        frame = QWidget()
        frame.setObjectName("plainBox")
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(splitter, 1)
        inner.addWidget(buttons)
        layout = QVBoxLayout(self)
        layout.addWidget(panel(frame))
        self._set_view(settings.get(_STATE, "ansicht", _LIST))
        self._update_buttons()

    def attach_repo(self, repo: Repository) -> None:
        """Datenbank übernehmen."""
        self.repo = repo

    # ------------------------------------------------------------ Listen
    def reload(self) -> None:
        """Seiten neu aus der Datenbank lesen (beim Anzeigen des Screens)."""
        if self.repo is None:
            return
        selected = set(self._selected_ids())
        rows = self.repo.pages()
        self.pages.setSortingEnabled(False)
        self.pages.setRowCount(len(rows))
        for index, page in enumerate(rows):
            self._fill_page_row(index, page)
            if page.id in selected:
                self.pages.selectRow(index)
        self.pages.setSortingEnabled(True)
        loaded = sum(p.downloads for p in rows)
        self.summary.setText(
            f"{len(rows)} {'Seite' if len(rows) == 1 else 'Seiten'}, "
            f"{loaded} {'Datei' if loaded == 1 else 'Dateien'} geladen"
        )
        self._refill_pages()
        self._on_page_selected()
        snackbar(f"Verlauf geladen: {self.summary.text()}")

    def _fill_page_row(self, index: int, page: PageRow) -> None:
        """Eine Zeile der Seitentabelle."""
        title = _Item(page.title or "–", page.title.lower())
        title.setData(_ID_ROLE, page.id)
        title.setToolTip(page.title)
        self.pages.setItem(index, 0, title)
        url = _Item(page.url)
        url.setToolTip(page.url)
        self.pages.setItem(index, 1, url)
        self.pages.setItem(index, 2, _Item(local_time(page.first_used), page.first_used))
        self.pages.setItem(index, 3, _Item(local_time(page.last_used), page.last_used))
        self.pages.setItem(index, 4, _Item(str(page.searches), page.searches))
        self.pages.setItem(index, 5, _Item(str(page.found), page.found))
        self.pages.setItem(index, 6, _Item(str(page.downloads), page.downloads))

    def _selected_ids(self) -> list[int]:
        """IDs der markierten Seiten."""
        ids = []
        for index in self.pages.selectionModel().selectedRows(0):
            cell = self.pages.item(index.row(), 0)
            if cell is not None:
                ids.append(int(cell.data(_ID_ROLE)))
        return ids

    def _selected_url(self) -> str:
        """Adresse der ersten markierten Seite (leer, wenn keine)."""
        rows = self.pages.selectionModel().selectedRows(1)
        if not rows:
            return ""
        cell = self.pages.item(rows[0].row(), 1)
        return cell.text() if cell is not None else ""

    def _on_page_selected(self) -> None:
        """Dateien der markierten Seite zeigen."""
        ids = self._selected_ids()
        self._fill_files(ids[0] if len(ids) == 1 else None)
        self._update_buttons()
        if len(ids) == 1:
            count = self.files.rowCount()
            snackbar(f"Seite markiert: {count} {'Datei' if count == 1 else 'Dateien'} geladen")

    def _fill_files(self, page_id: int | None, keep: set[int] | None = None) -> None:
        """Dateien einer Seite in Liste und Vorschau, ``keep`` bleibt markiert."""
        rows = self.repo.downloads(page_id) if self.repo and page_id is not None else []
        self._downloads = {d.id: d for d in rows}
        self.files.setSortingEnabled(False)
        self.files.clearSelection()
        self.files.setRowCount(len(rows))
        for index, d in enumerate(rows):
            name = _Item(Path(d.file_path).name)
            name.setData(_ID_ROLE, d.id)
            name.setToolTip(d.file_path)
            self.files.setItem(index, 0, name)
            self.files.setItem(index, 1, _Item(d.kind))
            self.files.setItem(index, 2, _Item(size_text(d.size), d.size))
            self.files.setItem(index, 3, _Item(local_time(d.loaded_at), d.loaded_at))
            url = _Item(d.url)
            url.setToolTip(d.url)
            self.files.setItem(index, 4, url)
            if keep and d.id in keep:
                self.files.selectRow(index)
        self.files.setSortingEnabled(True)
        self._refill_files()
        self.thumbs.clear()
        for d in rows:
            item = QListWidgetItem(self._thumb_icon(d), Path(d.file_path).name)
            item.setData(_ID_ROLE, d.id)
            item.setToolTip(f"{d.file_path}\n{d.kind}, {size_text(d.size)}")
            item.setSizeHint(self.thumbs.gridSize())
            self.thumbs.addItem(item)
            item.setSelected(bool(keep and d.id in keep))
        self._request_thumbnails()
        self._update_file_buttons()

    def _thumb_icon(self, d: DownloadRow) -> QIcon:
        """Vorschaubild, solange es fehlt das Symbol der Art."""
        image = self.loader.cached(d.file_path)
        if image is not None and not image.isNull():
            return _square(QPixmap.fromImage(image))
        symbol = icon(_KIND_ICONS.get(d.kind, "file-outline"))
        return _square(symbol.pixmap(THUMB_SIZE // 2, THUMB_SIZE // 2))

    def _request_thumbnails(self) -> None:
        """Vorschaubilder erst anfordern, wenn die Vorschau angezeigt wird."""
        if self.file_views.currentWidget() is not self.thumbs:
            return
        ffmpeg = config.current().ffmpeg
        for d in self._downloads.values():
            self.loader.request(d.file_path, d.kind, ffmpeg)

    def _on_thumbnail(self, path: str, image: QImage) -> None:
        """Ein Vorschaubild ist fertig: merken und in der Vorschau zeigen."""
        self.loader.store(path, image)
        if image.isNull():
            return
        for index in range(self.thumbs.count()):
            item = self.thumbs.item(index)
            d = self._downloads.get(int(item.data(_ID_ROLE)))
            if d is not None and d.file_path == path:
                item.setIcon(_square(QPixmap.fromImage(image)))

    def _set_view(self, view: str) -> None:
        """Liste oder Vorschaubilder zeigen, die Markierung wandert mit."""
        marked = {d.id for d in self._marked_files()}
        thumbs = view == _THUMBS
        self.file_views.setCurrentWidget(self.thumbs if thumbs else self.files)
        self.view_button.setText("Liste" if thumbs else "Vorschaubilder")
        self.view_button.setIcon(icon("view-list-outline" if thumbs else "view-grid-outline"))
        self.view_button.setToolTip(
            "Dateien als Tabelle zeigen" if thumbs else "Dateien als Vorschaubilder zeigen"
        )
        for row in range(self.files.rowCount()):
            cell = self.files.item(row, 0)
            if cell is not None and int(cell.data(_ID_ROLE)) in marked:
                self.files.selectRow(row)
        for index in range(self.thumbs.count()):
            item = self.thumbs.item(index)
            item.setSelected(int(item.data(_ID_ROLE)) in marked)
        self._request_thumbnails()

    def _toggle_view(self) -> None:
        """Knopf „Vorschaubilder“/„Liste“."""
        view = _LIST if self.file_views.currentWidget() is self.thumbs else _THUMBS
        self._set_view(view)
        settings.set(_STATE, "ansicht", view)
        snackbar("Ansicht: Vorschaubilder" if view == _THUMBS else "Ansicht: Liste")

    def _marked_files(self) -> list[DownloadRow]:
        """Markierte Dateien der angezeigten Ansicht, in Anzeigereihenfolge."""
        ids: list[int] = []
        if self.file_views.currentWidget() is self.thumbs:
            for index in range(self.thumbs.count()):
                item = self.thumbs.item(index)
                if item.isSelected():
                    ids.append(int(item.data(_ID_ROLE)))
        else:
            for row in sorted({i.row() for i in self.files.selectionModel().selectedRows()}):
                cell = self.files.item(row, 0)
                if cell is not None:
                    ids.append(int(cell.data(_ID_ROLE)))
        return [self._downloads[i] for i in ids if i in self._downloads]

    def _update_buttons(self) -> None:
        """Knöpfe nur mit markierter Seite."""
        count = len(self._selected_ids())
        self.again_button.setEnabled(count == 1)
        self.browser_button.setEnabled(count == 1)
        self.delete_button.setEnabled(count > 0)
        self._update_file_buttons()

    def _update_file_buttons(self) -> None:
        """„Umbenennen …“ bei genau einer, „Löschen (n) …“ bei mindestens einer
        markierten Datei."""
        count = len(self._marked_files())
        self.rename_button.setEnabled(count == 1)
        self.delete_files_button.setText(f"Löschen ({count}) …" if count else "Löschen …")
        self.delete_files_button.setEnabled(count > 0)

    # ------------------------------------------------------------ Knöpfe
    def _search_again(self) -> None:
        """Markierte Seite im Screen „Laden“ erneut durchsuchen."""
        url = self._selected_url()
        window = get_main_window()
        if url and window is not None:
            snackbar(f"Erneut durchsuchen: {url}")
            window.search(url)

    def _open_page(self) -> None:
        """Markierte Seite im Browser öffnen."""
        url = self._selected_url()
        if url:
            snackbar(f"Öffne im Browser: {url}")
            QDesktopServices.openUrl(QUrl(url))

    def _open_files(self) -> None:
        """Doppelklick/Enter: markierte Datei mit dem Standardprogramm öffnen."""
        marked = self._marked_files()
        if not marked:
            return
        path = Path(marked[0].file_path)
        if path.exists():
            snackbar(f"Öffne Datei {path.name}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            snackbar(f"Datei nicht mehr vorhanden: {path}")

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Dateiansichten: F2 umbenennen, Entf löschen, Enter öffnen, Esc hebt auf."""
        if (
            watched in (self.files, self.thumbs)
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
        ):
            actions = {
                Qt.Key.Key_F2: self._rename_file,
                Qt.Key.Key_Delete: self._delete_files,
                Qt.Key.Key_Return: self._open_files,
                Qt.Key.Key_Enter: self._open_files,
                Qt.Key.Key_Escape: lambda: (self.files.clearSelection(),
                                            self.thumbs.clearSelection()),
            }  # fmt: skip
            action = actions.get(Qt.Key(event.key()))
            if action is not None and self._marked_files():
                action()
                return True
        return super().eventFilter(watched, event)

    def _rename_file(self) -> None:
        """Markierte Datei auf der Platte und in der Datenbank umbenennen (/F17/)."""
        marked = self._marked_files()
        if len(marked) != 1 or self.repo is None:
            return
        d = marked[0]
        old = Path(d.file_path)
        if not old.exists():
            snackbar(f"Datei nicht mehr vorhanden: {old}")
            return
        text, ok = QInputDialog.getText(
            self, "Datei umbenennen", "Neuer Name:", QLineEdit.EchoMode.Normal, old.name
        )
        name = text.strip()
        if not ok or name == old.name:
            snackbar("Umbenennen abgebrochen")
            return
        problem = rename_problem(old, name)
        if problem:
            QMessageBox.warning(self, "Umbenennen nicht möglich", problem)
            snackbar(f"Umbenennen nicht möglich: {problem}")
            return
        new = old.with_name(name if Path(name).suffix else name + old.suffix)
        try:
            old.rename(new)
        except OSError as exc:
            QMessageBox.warning(self, "Umbenennen nicht möglich", str(exc))
            snackbar(f"Umbenennen nicht möglich: {exc}")
            return
        self.repo.rename_download(d.id, str(new))
        image = self.loader.cached(d.file_path)
        self.loader.forget(d.file_path)
        if image is not None:
            self.loader.store(str(new), image)
        ids = self._selected_ids()
        self._fill_files(ids[0] if len(ids) == 1 else None, keep={d.id})
        snackbar(f"Umbenannt: {old.name} → {new.name}")

    def _delete_files(self) -> None:
        """Markierte Dateien nach Rückfrage in den Papierkorb und aus der Datenbank
        (/F17/). Schon fehlende Dateien verschwinden nur aus der Datenbank."""
        marked = self._marked_files()
        if not marked or self.repo is None:
            return
        names = [Path(d.file_path).name for d in marked]
        listed = "\n".join(names[:_MAX_LISTED])
        if len(names) > _MAX_LISTED:
            listed += f"\n… und {len(names) - _MAX_LISTED} weitere"
        count = f"{len(marked)} {'Datei' if len(marked) == 1 else 'Dateien'}"
        answer = QMessageBox.warning(
            self,
            "Wirklich löschen?",
            f"{count} löschen?\n\n{listed}\n\nDie Dateien kommen in den Papierkorb. Eine "
            "spätere Suche bietet sie wieder zum Herunterladen an.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            snackbar("Löschen abgebrochen")
            return
        done, failed = delete_files(marked)
        self.repo.delete_downloads([d.id for d in done])
        for d in done:
            self.loader.forget(d.file_path)
        self.reload()  # Zähler der Seite und Dateiliste neu
        if failed:
            QMessageBox.warning(
                self,
                "Nicht alle gelöscht",
                "Diese Dateien ließen sich nicht in den Papierkorb legen:\n\n"
                + "\n".join(Path(d.file_path).name for d in failed[:_MAX_LISTED]),
            )
        snackbar(
            f"{len(done)} {'Datei' if len(done) == 1 else 'Dateien'} gelöscht"
            + (f", {len(failed)} nicht möglich" if failed else "")
        )

    def persist_settings(self) -> None:
        """Gewählte Ansicht nach state.ini (MainWindow ruft dies beim Schliessen)."""
        thumbs = self.file_views.currentWidget() is self.thumbs
        settings.set(_STATE, "ansicht", _THUMBS if thumbs else _LIST)

    def shutdown(self) -> None:
        """Beim Beenden: wartende Vorschaubilder verwerfen."""
        self.loader.shutdown()

    def _delete(self) -> None:
        """Markierte Seiten nach Rückfrage aus dem Verlauf entfernen."""
        ids = self._selected_ids()
        if not ids or self.repo is None:
            return
        answer = QMessageBox.question(
            self,
            "Aus dem Verlauf löschen?",
            f"{len(ids)} Seite(n) aus dem Verlauf löschen? Heruntergeladene Dateien bleiben "
            "auf der Platte und werden weiter als schon geladen erkannt.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            snackbar("Löschen abgebrochen")
            return
        self.repo.delete_pages(ids)
        self.pages.clearSelection()
        self.reload()
        snackbar(f"{len(ids)} Seite(n) aus dem Verlauf gelöscht")


def _square(pixmap: QPixmap) -> QIcon:
    """Bild mittig auf ein durchsichtiges Quadrat, damit alle Namen auf einer Höhe stehen."""
    canvas = QPixmap(THUMB_SIZE, THUMB_SIZE)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.drawPixmap(
        (THUMB_SIZE - pixmap.width()) // 2, (THUMB_SIZE - pixmap.height()) // 2, pixmap
    )
    painter.end()
    return QIcon(canvas)


def rename_problem(old: Path, name: str) -> str:
    """Grund, warum ``old`` nicht ``name`` heißen kann, sonst leer."""
    if not name or name in (".", ".."):
        return "Der Name ist leer."
    if "/" in name or "\\" in name:
        return "Der Name darf keinen Schrägstrich enthalten."
    target = old.with_name(name if Path(name).suffix else name + old.suffix)
    if target.exists() and target != old:
        return f"„{target.name}“ gibt es in diesem Ordner schon."
    return ""


def delete_files(rows: list[DownloadRow]) -> tuple[list[DownloadRow], list[DownloadRow]]:
    """Dateien in den Papierkorb legen; liefert (erledigt, gescheitert). Eine schon
    fehlende Datei gilt als erledigt."""
    done: list[DownloadRow] = []
    failed: list[DownloadRow] = []
    for d in rows:
        path = Path(d.file_path)
        if not path.exists() or QFile.moveToTrash(str(path)):
            done.append(d)
        else:
            failed.append(d)
    return done, failed
