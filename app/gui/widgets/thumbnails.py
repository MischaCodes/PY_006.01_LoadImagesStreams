"""Vorschaubilder geladener Dateien im Hintergrund erzeugen (Screen „Verlauf“, /F15/).

Bilder liest ``QImageReader`` gleich verkleinert (``setScaledSize``), Videos und Streams
liefern ein Standbild über ffmpeg, Audio bekommt nur ein Symbol. Die Arbeit läuft in
zwei Threads, das Ergebnis kommt per Signal in den GUI-Thread (wie ``app.jobs``) und
bleibt für die Laufzeit im Speicher, damit ein erneutes Umschalten nichts neu liest.
"""

from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QImage, QImageReader

THUMB_SIZE = 160  # Kantenlänge in Pixeln
_FFMPEG_TIMEOUT_S = 15


class ThumbnailLoader(QObject):
    """Erzeugt Vorschaubilder nebenläufig, ``ready(path, image)`` meldet jedes einzelne
    (leeres ``QImage``, wenn keins möglich war)."""

    ready = Signal(str, QImage)

    def __init__(self) -> None:
        """Zwei Arbeits-Threads, leerer Zwischenspeicher."""
        super().__init__()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="thumb")
        self._cache: dict[str, QImage] = {}
        self._pending: set[str] = set()

    def cached(self, path: str) -> QImage | None:
        """Schon erzeugtes Vorschaubild oder ``None``."""
        return self._cache.get(path)

    def request(self, path: str, kind: str, ffmpeg: str) -> None:
        """Vorschaubild anfordern; schon vorhandene bzw. angeforderte werden übergangen."""
        if path in self._cache or path in self._pending:
            return
        self._pending.add(path)
        self._pool.submit(self._work, path, kind, ffmpeg)

    def forget(self, path: str) -> None:
        """Eintrag verwerfen (Datei umbenannt oder gelöscht)."""
        self._cache.pop(path, None)

    def shutdown(self) -> None:
        """Wartende Aufträge verwerfen (beim Beenden)."""
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _work(self, path: str, kind: str, ffmpeg: str) -> None:
        """Im Arbeits-Thread: Bild erzeugen und melden."""
        try:
            image = make_thumbnail(Path(path), kind, ffmpeg)
        except Exception:  # noqa: BLE001 - kaputte Datei darf den Thread nicht beenden
            image = QImage()
        self.ready.emit(path, image)

    def store(self, path: str, image: QImage) -> None:
        """Im GUI-Thread: Ergebnis merken (vom Empfänger von ``ready`` aufgerufen)."""
        self._pending.discard(path)
        self._cache[path] = image


def make_thumbnail(path: Path, kind: str, ffmpeg: str) -> QImage:
    """Verkleinertes Bild einer Datei, leer wenn die Art keins hat oder es scheitert."""
    if not path.is_file():
        return QImage()
    if kind == "Bild":
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)  # EXIF-Drehung beachten
        size = reader.size()
        if size.isValid() and (size.width() > THUMB_SIZE or size.height() > THUMB_SIZE):
            reader.setScaledSize(
                size.scaled(QSize(THUMB_SIZE, THUMB_SIZE), Qt.AspectRatioMode.KeepAspectRatio)
            )
        return reader.read()
    if kind in ("Video", "Stream") and ffmpeg:
        # erst nach 3 s (Vorspann oft schwarz), bei kurzen Videos das erste Bild
        for seek in ("3", "0"):
            image = _ffmpeg_frame(path, ffmpeg, seek)
            if not image.isNull():
                return image
    return QImage()


def _ffmpeg_frame(path: Path, ffmpeg: str, seek: str) -> QImage:
    """Ein Standbild als PNG über eine Pipe von ffmpeg."""
    command = [
        ffmpeg, "-nostdin", "-loglevel", "error", "-ss", seek, "-i", str(path),
        "-frames:v", "1", "-vf", f"scale={THUMB_SIZE}:-2",
        "-f", "image2pipe", "-c:v", "png", "-",
    ]  # fmt: skip
    try:
        done = subprocess.run(command, capture_output=True, timeout=_FFMPEG_TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired:
        return QImage()
    except OSError:  # ffmpeg fehlt
        return QImage()
    image = QImage()
    if done.returncode == 0 and done.stdout:
        image.loadFromData(done.stdout, "PNG")
    return image
