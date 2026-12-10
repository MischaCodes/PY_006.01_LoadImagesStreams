"""GUI-Tests (offscreen): Hauptfenster, Suche und Download über die Oberfläche."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import config
from app.db.database import connect


def _app() -> QApplication:
    """Eine QApplication für alle Tests."""
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _wait(condition: Callable[[], bool], seconds: float = 20) -> None:
    """Ereignisse verarbeiten, bis ``condition`` gilt."""
    app = _app()
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "Zeitüberschreitung"
        app.processEvents()
        time.sleep(0.02)


def test_main_window_builds_and_closes() -> None:
    """Hauptfenster mit allen Screens; close() aus dem Programm fragt nicht nach."""
    app = _app()
    from app.gui.main_window import MainWindow

    window = MainWindow(conn=connect(":memory:"))
    window.show_initial()
    for row in range(window.nav_rail.count()):
        window.nav_rail.setCurrentRow(row)
        app.processEvents()
    window.close()


def test_settings_form_roundtrip() -> None:
    """Das Formular gibt genau die geladenen Werte zurück."""
    _app()
    from app.gui.screens.settings_screen import SettingsScreen

    screen = SettingsScreen()
    values = {key: p.default for key, p in config.PARAMS.items()}
    values[("ablage", "vorhanden")] = "ueberspringen"
    values[("netz", "robots")] = "false"
    values[("suche", "max_seitennummer")] = "250"
    screen._load(values)
    assert screen._collect() == values


def test_scan_and_download_via_gui(site: str, tmp_path: Path) -> None:
    """Seitenbereich durchsuchen, Adresse einmal in der Datenbank, herunterladen,
    erneute Suche zeigt Geladenes als „schon geladen“."""
    _app()
    from app.gui.main_window import MainWindow
    from app.gui.screens.load_screen import COL_CHECK, COL_STATUS

    values = {key: p.default for key, p in config.PARAMS.items()}
    values[("ablage", "ordner")] = str(tmp_path / "ziel")
    values[("suche", "ytdlp")] = "false"
    values[("netz", "robots")] = "false"
    config.save(values)
    try:
        window = MainWindow(conn=connect(":memory:"))
        screen = window.load_screen
        screen.range_check.setChecked(True)
        screen.page_from.setValue(1)
        screen.page_to.setValue(2)
        screen.start_scan(f"{site}/gallery.html")
        _wait(lambda: not screen.busy)
        assert screen.table.rowCount() >= 7
        assert [p.url for p in window.repo.pages()] == [f"{site}/gallery.html"]

        # nur Bilder herunterladen
        for kind, check in screen.kind_checks.items():
            check.setChecked(kind == "Bild")
        screen._check_visible(True)
        screen._start_download()
        # während des Downloads ist alles außer „Abbrechen“ gesperrt
        assert screen.busy
        assert not window.nav_rail.isEnabled()
        for widget in (screen.url_box, screen.scan_button, screen.filter_edit,
                       screen.all_button, screen.download_button, screen.range_check,
                       screen.page_from, *screen.kind_checks.values()):  # fmt: skip
            assert not widget.isEnabled(), widget
        assert screen.cancel_button.isVisibleTo(screen) and screen.cancel_button.isEnabled()
        first = screen.table.item(0, COL_CHECK)
        assert first is not None
        assert not first.flags() & Qt.ItemFlag.ItemIsUserCheckable
        assert window.activity.text().startswith("Download")
        assert window.statusBar().currentMessage().startswith("Download")
        _wait(lambda: not screen.busy)
        assert window.nav_rail.isEnabled() and screen.url_box.isEnabled()
        assert first.flags() & Qt.ItemFlag.ItemIsUserCheckable
        assert window.activity.text() == "Bereit"
        assert window.statusBar().currentMessage().startswith("Download beendet")
        loaded = list((tmp_path / "ziel" / "Bilder" / "127.0.0.1").iterdir())
        names = {p.name for p in loaded}
        assert names >= {"big2.png", "poster.png"}
        assert not (tmp_path / "ziel" / "Videos").exists()  # nur Bilder gewählt
        # gleicher Inhalt: je nach Reihenfolge der parallelen Downloads genau einer
        assert len(names & {"big1.png", "og.png"}) == 1

        screen.start_scan(f"{site}/gallery.html")
        _wait(lambda: not screen.busy)
        assert window.repo.pages()[0].searches == 2
        assert len(window.repo.pages()) == 1
        statuses = {
            screen.table.item(r, COL_STATUS).text()  # type: ignore[union-attr]
            for r in range(screen.table.rowCount())
            if screen.table.item(r, COL_CHECK).checkState() == Qt.CheckState.Unchecked  # type: ignore[union-attr]
        }
        assert "schon geladen" in statuses
        window.close()
    finally:
        config.save({key: p.default for key, p in config.PARAMS.items()})


def _screen_with_rows(count: int):  # noqa: ANN202 - LoadScreen, Import erst nach QApplication
    """Screen „Laden“ mit ``count`` erfundenen Funden (ohne Netz)."""
    _app()
    from app.gui.screens.load_screen import LoadScreen
    from app.scanner import Found, ScanResult

    screen = LoadScreen()
    items = [
        Found(f"https://x.org/{'thumb' if i % 2 else 'img'}/b{i}.jpg", "Bild", "https://x.org/",
              f"b{i}.jpg")
        for i in range(count)
    ]  # fmt: skip
    screen._on_scan_finished(ScanResult("https://x.org/", "X", items, ["https://x.org/"]))
    return screen


def test_status_updates_stay_cheap() -> None:
    """Statuszellen ändern zählt nicht jedes Mal alle Zeilen neu (GUI fror beim
    Download ein, Errors.md Nr. 1): 20 000 Änderungen bei 3 000 Zeilen unter 2 s."""
    screen = _screen_with_rows(3000)
    start = time.monotonic()
    for n in range(20000):
        screen._set_status(n % 3000, f"{n % 100} %")
    assert time.monotonic() - start < 2


def test_remove_marked_rows_single_and_bulk(monkeypatch) -> None:  # noqa: ANN001
    """Wie PY_001.01: markierte Zeilen nach Rückfrage entfernen, einzeln und viele auf
    einmal (Strg+A); Knopf zeigt die Anzahl, Esc hebt die Markierung auf."""
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QMessageBox

    screen = _screen_with_rows(10)
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes,
               QMessageBox.StandardButton.Yes]  # fmt: skip
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_k: answers.pop(0))
    screen.show()
    screen.table.setFocus()

    screen.table.selectRow(3)
    assert screen.remove_button.text() == "Markierte entfernen (1)"
    screen._remove_marked()  # Abbrechen
    assert screen.table.rowCount() == 10
    screen._remove_marked()  # Ja
    assert screen.table.rowCount() == 9

    screen.table.selectAll()
    assert screen.remove_button.text() == "Markierte entfernen (9)"
    QTest.keyClick(screen.table, Qt.Key.Key_Escape)
    assert not screen.remove_button.isEnabled()
    screen.table.selectRow(0)
    QTest.keyClick(screen.table, Qt.Key.Key_Delete)  # Rückfrage: Ja
    assert screen.table.rowCount() == 8

    screen.table.selectAll()
    screen.remove_rows(screen._marked_rows())
    assert screen.table.rowCount() == 0
    assert not answers


def test_status_cleared_single_and_on_new_download(monkeypatch) -> None:  # noqa: ANN001
    """Rücktaste leert den Status der markierten Zeilen, ein neuer Download alle."""
    from PySide6.QtTest import QTest

    from app.jobs import DownloadJob

    screen = _screen_with_rows(4)
    screen.show()
    screen.table.setFocus()
    for row in range(4):
        screen._set_status(row, "Fehler", "#d32f2f")
    screen.table.selectRow(1)
    assert screen.clear_button.text() == "Status löschen (1)"
    QTest.keyClick(screen.table, Qt.Key.Key_Backspace)
    assert _statuses(screen) == ["Fehler", "", "Fehler", "Fehler"]

    monkeypatch.setattr(DownloadJob, "start", lambda self: None)
    for row in range(4):
        cell = screen.table.item(row, 0)
        assert cell is not None
        cell.setCheckState(Qt.CheckState.Checked if row == 0 else Qt.CheckState.Unchecked)
    screen._start_download()
    assert _statuses(screen) == ["wartet …", "", "", ""]
    first = screen.table.item(0, 6)
    assert first is not None and first.data(Qt.ItemDataRole.ForegroundRole) is None
    screen.download_job = None


def _statuses(screen) -> list[str]:  # noqa: ANN001
    """Texte der Spalte „Status“."""
    return [
        c.text() if (c := screen.table.item(r, 6)) else "" for r in range(screen.table.rowCount())
    ]


def test_page_number_capped_and_reported(monkeypatch) -> None:  # noqa: ANN001
    """Eine Seitennummer über der Einstellung wird gekappt und gemeldet."""
    from app.gui.screens import load_screen

    messages: list[str] = []
    monkeypatch.setattr(load_screen, "snackbar", messages.append)
    screen = _screen_with_rows(0)
    screen.range_check.setChecked(True)
    top = config.current().max_page_number
    screen.page_to.setValue(top + 50)
    assert screen.page_to.value() == top
    assert any("Höchste Seitennummer" in m for m in messages)
    assert "erreicht" in screen.range_hint.text()


def test_history_rename_delete_and_thumbnails(monkeypatch, tmp_path: Path) -> None:  # noqa: ANN001
    """Verlauf: Datei umbenennen, Ansicht umschalten (Vorschaubild entsteht), löschen."""
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from app.db.repository import Repository
    from app.gui.screens import history_screen
    from tests.conftest import make_png

    _app()
    repo = Repository(connect(":memory:"))
    page = repo.record_page("https://x.org/", "X")
    for name in ("a.png", "b.png"):
        make_png(tmp_path / name, 300, 200)
        repo.record_download(f"https://x.org/{name}", page, "Bild", str(tmp_path / name), 9, name)
    trashed: list[str] = []
    monkeypatch.setattr(
        history_screen.QFile, "moveToTrash", lambda p: trashed.append(p) or Path(p).unlink() is None
    )
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("neu", True))
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_k: QMessageBox.StandardButton.Yes)

    screen = history_screen.HistoryScreen()
    screen.attach_repo(repo)
    screen._set_view(history_screen._LIST)
    screen.reload()
    screen.pages.selectRow(0)
    assert screen.files.rowCount() == 2
    screen.files.selectRow(0)  # neueste zuerst: b.png
    screen._rename_file()
    assert (tmp_path / "neu.png").exists() and not (tmp_path / "b.png").exists()
    assert sorted(Path(d.file_path).name for d in repo.downloads(page)) == ["a.png", "neu.png"]

    screen._toggle_view()
    assert screen.file_views.currentWidget() is screen.thumbs
    assert screen.thumbs.count() == 2
    _wait(lambda: screen.loader.cached(str(tmp_path / "a.png")) is not None)
    thumb = screen.loader.cached(str(tmp_path / "a.png"))
    assert thumb is not None and thumb.width() == 160

    screen.thumbs.selectAll()
    assert screen.delete_files_button.text() == "Löschen (2) …"
    screen._delete_files()
    assert len(trashed) == 2 and repo.downloads(page) == []
    assert screen.thumbs.count() == 0
    screen._set_view(history_screen._LIST)
    screen.shutdown()
