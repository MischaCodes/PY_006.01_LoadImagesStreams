"""Suche und Download im Hintergrund, mit Qt-Signalen an die GUI.

Beide Jobs laufen in Python-Threads. Die Signale gehören zu ``QObject``-Instanzen im
GUI-Thread, Qt stellt sie deshalb in dessen Ereignisschleife zu: Die GUI (und damit
die Datenbank) wird nur im GUI-Thread angefasst.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from app import scanner
from app.config import Config
from app.debug import get_logger
from app.downloader import Downloader, Known, Outcome
from app.scanner import Found, ScanError, ScanResult

_log = get_logger("jobs")
_PROGRESS_S = 0.25


class ScanJob(QObject):
    """Durchsucht eine Seite (``scanner.scan``) in einem eigenen Thread."""

    progress = Signal(str)
    finished = Signal(object)  # ScanResult
    failed = Signal(str)

    def __init__(self, url: str, cfg: Config, pages: list[str] | None = None) -> None:
        """Merkt sich Adresse, Seitenbereich und Einstellungen; ``start`` beginnt."""
        super().__init__()
        self.url = url
        self.pages = pages
        self.cfg = cfg
        self.cancel = threading.Event()
        self._thread = threading.Thread(target=self._run, name="scan", daemon=True)

    def start(self) -> None:
        """Startet die Suche."""
        self._thread.start()

    def _run(self) -> None:
        """Thread: sucht und meldet Ergebnis bzw. Fehler."""
        try:
            result: ScanResult = scanner.scan(
                self.url,
                self.cfg,
                pages=self.pages,
                progress=self.progress.emit,
                cancel=self.cancel,
            )
        except ScanError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - unerwartet: melden statt still sterben
            _log.exception("Suche gescheitert")
            self.failed.emit(f"Unerwarteter Fehler: {exc}")
            return
        self.finished.emit(result)


class DownloadJob(QObject):
    """Lädt mehrere Dateien parallel (Einstellung „Gleichzeitig“)."""

    item_progress = Signal(int, str)  # Zeile, Fortschrittstext
    item_done = Signal(int, object)  # Zeile, Outcome
    finished = Signal(bool)  # True = abgebrochen

    def __init__(self, items: list[tuple[int, Found]], cfg: Config, known: Known) -> None:
        """``items``: (Tabellenzeile, Fund) je Datei."""
        super().__init__()
        self.items = items
        self.cfg = cfg
        self.cancel = threading.Event()
        self.downloader = Downloader(cfg, known, self.cancel)
        self._thread = threading.Thread(target=self._run, name="download", daemon=True)

    def start(self) -> None:
        """Startet die Downloads."""
        self._thread.start()

    def _one(self, row: int, item: Found) -> None:
        """Eine Datei laden und das Ergebnis melden."""
        self.item_progress.emit(row, "lädt …")
        last = 0.0

        def progress(text: str) -> None:
            """Fortschritt höchstens alle ``_PROGRESS_S`` Sekunden melden – je Block
            gemeldet, überschwemmten die Signale bei schneller Leitung die GUI."""
            nonlocal last
            now = time.monotonic()
            if now - last >= _PROGRESS_S:
                last = now
                self.item_progress.emit(row, text)

        outcome: Outcome = self.downloader.download(item, progress)
        self.item_done.emit(row, outcome)

    def _run(self) -> None:
        """Thread: verteilt die Dateien auf den Pool und wartet auf alle."""
        with ThreadPoolExecutor(max_workers=self.cfg.parallel) as pool:
            for future in [pool.submit(self._one, row, item) for row, item in self.items]:
                try:
                    future.result()
                except Exception:  # noqa: BLE001 - Downloader fängt selbst, hier nur Absicherung
                    _log.exception("Download-Thread gescheitert")
        self.finished.emit(self.cancel.is_set())

    def wait(self, timeout: float | None = None) -> None:
        """Wartet auf das Ende (beim Beenden des Programms)."""
        if self._thread.is_alive():
            self._thread.join(timeout)
