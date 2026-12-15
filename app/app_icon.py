"""Programm-Symbol der App: weißes Symbol (Material Design Icons) auf einer farbigen,
abgerundeten Kachel – für Fenster, Taskleiste und die Programmdatei.

Symbol und Farbe stehen in ``app/__init__.py`` (``APP_ICON``, ``APP_ICON_COLOR``); jede
App hat ihre eigene Kombination, damit man sie auf dem Desktop auseinanderhält. Diese
Datei ist in allen Projekten gleich (Quelle: PY_000.01_ProjectTemplate) – nichts
projektspezifisch hier ändern.

``py -m app.app_icon <ziel.ico>`` schreibt das Symbol als ICO (16 bis 256 Pixel); der
Rollout (PY_000.11_RollOut/build_rollout.py) nutzt das für die Programmdatei.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPixmap

import app

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
_GLYPH_SHARE = 0.62  # Anteil des Symbols an der Kachelkante
_CORNER_SHARE = 0.22  # Eckenradius als Anteil der Kachelkante


def render(size: int) -> QImage:
    """Quadratisches Bild ``size`` x ``size`` Pixel: Kachel in ``APP_ICON_COLOR`` mit dem
    weißen Symbol ``APP_ICON`` in der Mitte (durchsichtiger Rand außerhalb der Ecken)."""
    import qtawesome as qta

    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(app.APP_ICON_COLOR))
    radius = size * _CORNER_SHARE
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
    glyph = max(1, round(size * _GLYPH_SHARE))
    pixmap = qta.icon(f"mdi6.{app.APP_ICON}", color="white").pixmap(glyph, glyph)
    painter.drawPixmap((size - pixmap.width()) // 2, (size - pixmap.height()) // 2, pixmap)
    painter.end()
    return image


def app_icon() -> QIcon:
    """Das Programm-Symbol als ``QIcon`` (Fenster und Taskleiste); braucht eine
    ``QApplication``."""
    icon = QIcon()
    for size in ICO_SIZES:
        icon.addPixmap(QPixmap.fromImage(render(size)))
    return icon


def _png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


def write_ico(target: Path) -> None:
    """Schreibt das Symbol als ICO mit PNG-Bildern aller ``ICO_SIZES`` (ab Windows Vista).
    Braucht eine ``QGuiApplication``."""
    blobs = [(size, _png(render(size))) for size in ICO_SIZES]
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = len(header) + 16 * len(blobs)
    entries = b""
    for size, blob in blobs:
        edge = 0 if size >= 256 else size  # 0 steht für 256
        entries += struct.pack("<BBBBHHII", edge, edge, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(header + entries + b"".join(blob for _size, blob in blobs))


def main(argv: list[str]) -> int:
    """``py -m app.app_icon <ziel.ico>``."""
    if len(argv) != 1:
        print("Aufruf: py -m app.app_icon <ziel.ico>", file=sys.stderr)
        return 2
    _qt = QGuiApplication.instance() or QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
    write_ico(Path(argv[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
