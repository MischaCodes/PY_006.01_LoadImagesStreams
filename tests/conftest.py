"""Gemeinsame Test-Einstellungen und ein lokaler HTTP-Server mit Testseiten."""

from __future__ import annotations

import os
import tempfile

# Datenordner (config.ini, state.ini, Datenbank) auf ein Wegwerf-Verzeichnis – vor jedem
# Import von app.*, damit kein Test die echten Daten in ~/Dataspace sieht.
os.environ["MWG_DATASPACE"] = tempfile.mkdtemp(prefix="loadimagesstreams-test-data-")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Wie beim Programmstart: eine vom Snap-VS-Code vererbte Umgebung bereinigen, bevor
# irgendein Test PySide6 laedt (siehe main.py).
from main import clean_snap_environment  # noqa: E402

clean_snap_environment()

import functools  # noqa: E402
import threading  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402


def make_png(path: Path, width: int, height: int, color: str = "#3366cc") -> None:
    """Schreibt ein einfarbiges PNG."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    assert image.save(str(path))  # Format aus der Endung


GALLERY = """<!doctype html><html><head><title>Galerie {n}</title>
<meta property="og:image" content="/img/og.png">
<link rel="license" href="https://creativecommons.org/licenses/by-sa/4.0/">
</head><body>
<img src="img/big{n}.png" alt="Großes Bild {n}">
<img src="img/pixel.png" width="1" height="1">
<img srcset="img/small.png 100w, img/big{n}.png 800w" src="img/small.png">
<video src="media/clip.mp4" poster="img/poster.png"></video>
<a href="media/song.mp3">Lied</a>
<a href="seite2.html">weiter</a>
<script>var cfg = {{"hls":"http:\\/\\/HOST\\/live\\/index.m3u8"}};</script>
</body></html>"""


_ROOTS: dict[str, Path] = {}
_BUSY_HITS: dict[str, int] = {}  # Abrufe je /busy/-Adresse (429-Test)


def site_root(site: str) -> Path:
    """Wurzelordner des Testservers mit der Basisadresse ``site``."""
    return _ROOTS[site]


@pytest.fixture
def site(tmp_path: Path) -> Iterator[str]:
    """Lokaler Server mit Galerie-Seiten (gallery.html?page=n liefert dieselbe Datei),
    Bildern und Mediendateien; liefert die Basisadresse."""
    root = tmp_path / "www"
    (root / "img").mkdir(parents=True)
    (root / "media").mkdir()
    for n in (1, 2, 3):
        make_png(root / "img" / f"big{n}.png", 400 + n, 300, "#336699")
    make_png(root / "img" / "pixel.png", 1, 1)
    make_png(root / "img" / "small.png", 40, 40)
    make_png(root / "img" / "og.png", 401, 300, "#336699")  # gleicher Inhalt wie big1.png
    make_png(root / "img" / "poster.png", 640, 360, "#aa0000")
    (root / "media" / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 5000)
    (root / "media" / "song.mp3").write_bytes(b"ID3" + b"1" * 3000)
    (root / "seite2.html").write_text(
        '<html><body><img src="img/poster.png"><img src="img/big3.png"></body></html>',
        encoding="utf-8",
    )

    class Handler(SimpleHTTPRequestHandler):
        """Liefert für gallery.html?page=n die Galerie mit Nummer n."""

        def do_GET(self) -> None:  # noqa: N802
            if self.path.startswith("/busy/"):  # erst überlastet, dann die Datei
                hits = _BUSY_HITS.get(self.path, 0)
                _BUSY_HITS[self.path] = hits + 1
                if hits < 2:
                    self.send_response(429)
                    self.send_header("Retry-After", "0.1")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.path = "/img/big2.png"
            if self.path.startswith("/gallery.html"):
                n = self.path.rsplit("page=", 1)[1] if "page=" in self.path else "1"
                host = self.headers.get("Host", "")
                body = GALLERY.format(n=n).replace("HOST", host).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=root))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    _ROOTS[base] = root
    try:
        yield base
    finally:
        server.shutdown()
