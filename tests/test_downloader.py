"""Download gegen den lokalen Testserver: Duplikate, Größenfilter, Namenskonflikte."""

from __future__ import annotations

import shutil
import subprocess
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from app import config
from app.downloader import (
    LOADED,
    SKIPPED_EXISTS,
    SKIPPED_KNOWN,
    TOO_SMALL,
    Downloader,
    Known,
    free_path,
    target_folder,
)
from app.scanner import Found
from tests.conftest import site_root


def _cfg(tmp_path: Path, **changes: object) -> config.Config:
    """Standardwerte mit Zielordner im Temp-Verzeichnis."""
    return replace(config.defaults(), target_dir=tmp_path / "ziel", **changes)  # type: ignore[arg-type]


def _item(site: str, path: str, kind: str = "Bild") -> Found:
    """Fund auf der Testseite."""
    return Found(f"{site}{path}", kind, f"{site}/gallery.html", Path(path).name)


def test_download_and_duplicates(site: str, tmp_path: Path) -> None:
    """Gleicher Inhalt unter anderer Adresse und bekannte Adresse werden übersprungen."""
    cfg = _cfg(tmp_path)
    known = Known()
    loader = Downloader(cfg, known, threading.Event())
    first = loader.download(_item(site, "/img/big1.png"))
    assert first.status == LOADED and first.path is not None
    assert first.path.parent.name == "127.0.0.1"  # Unterordner je Domain
    assert first.path.read_bytes()[:4] == b"\x89PNG"
    twin = loader.download(_item(site, "/img/og.png"))  # gleicher Inhalt
    assert twin.status == SKIPPED_KNOWN
    known.urls.add(f"{site}/img/big2.png")
    assert loader.download(_item(site, "/img/big2.png")).status == SKIPPED_KNOWN
    assert sorted(p.name for p in first.path.parent.iterdir()) == ["big1.png"]


def test_too_small_and_existing(site: str, tmp_path: Path) -> None:
    """Zu kleines Bild wird nicht gespeichert; vorhandene Datei je nach Einstellung."""
    loader = Downloader(_cfg(tmp_path), Known(), threading.Event())
    assert loader.download(_item(site, "/img/small.png")).status == TOO_SMALL
    video = loader.download(_item(site, "/media/clip.mp4", "Video"))
    assert video.status == LOADED
    skip = Downloader(
        _cfg(tmp_path, existing="ueberspringen", skip_duplicates=False), Known(), threading.Event()
    )
    assert skip.download(_item(site, "/media/clip.mp4", "Video")).status == SKIPPED_EXISTS
    number = Downloader(_cfg(tmp_path, skip_duplicates=False), Known(), threading.Event())
    again = number.download(_item(site, "/media/clip.mp4", "Video"))
    assert again.path is not None and again.path.name == "clip-2.mp4"


def test_retry_after_overload(site: str, tmp_path: Path) -> None:
    """HTTP 429 mit Retry-After: nach zwei Pausen klappt der dritte Versuch; ohne
    Wiederholungen bleibt es ein Fehler."""
    messages: list[str] = []
    loader = Downloader(_cfg(tmp_path), Known(), threading.Event())
    outcome = loader.download(_item(site, "/busy/a.png"), messages.append)
    assert outcome.status == LOADED
    assert any("überlastet" in m for m in messages)
    strict = Downloader(_cfg(tmp_path, retries=0), Known(), threading.Event())
    failed = strict.download(_item(site, "/busy/b.png"))
    assert failed.status == "Fehler" and "429" in failed.message
    assert "Wiederholungen erreicht" in failed.message


def test_free_path(tmp_path: Path) -> None:
    """Nummerieren berücksichtigt vorhandene und reservierte Namen."""
    (tmp_path / "a.png").write_bytes(b"x")
    assert free_path(tmp_path, "a.png", "nummerieren", {tmp_path / "a-2.png"}) == (
        tmp_path / "a-3.png"
    )
    assert free_path(tmp_path, "a.png", "ueberspringen") is None
    assert free_path(tmp_path, "a.png", "ueberschreiben") == tmp_path / "a.png"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg fehlt")
def test_stream_via_ffmpeg(site: str, tmp_path: Path) -> None:
    """Ein HLS-Stream (index.m3u8) wird von ffmpeg zu einer MP4-Datei zusammengesetzt."""
    www = Path(site_root(site))
    (www / "live").mkdir(exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
            "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3", "-c:v", "libx264",
            "-c:a", "aac", "-f", "hls", "-hls_time", "1", str(www / "live" / "index.m3u8"),
        ],
        check=True,
    )  # fmt: skip
    item = Found(f"{site}/live/index.m3u8", "Stream", f"{site}/stream.html", "index.m3u8",
                 via="ffmpeg")  # fmt: skip
    outcome = Downloader(_cfg(tmp_path), Known(), threading.Event()).download(item)
    assert outcome.status == LOADED, outcome.message
    assert outcome.path is not None and outcome.path.suffix == ".mp4"
    assert outcome.path.name == "127.0.0.1_index.mp4"
    assert outcome.size > 1000


def test_kind_folders(tmp_path: Path) -> None:
    """Jede Art in ihren Ordner: Name unter dem Zielordner, voller Pfad, leer = Zielordner."""
    cfg = _cfg(tmp_path, kind_dirs={"Bild": "Bilder", "Video": str(tmp_path / "Filme"),
                                    "Stream": "", "Audio": "Audio"})  # fmt: skip
    page = "https://www.example.org/x"
    assert target_folder(cfg, page, "Bild") == tmp_path / "ziel" / "Bilder" / "example.org"
    assert target_folder(cfg, page, "Video") == tmp_path / "Filme" / "example.org"
    assert target_folder(cfg, page, "Stream") == tmp_path / "ziel" / "example.org"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg nicht installiert")
def test_video_saved_as_mp4(site: str, tmp_path: Path) -> None:
    """Ein webm-Video landet als mp4 im Ordner für Videos; ohne ffmpeg bleibt webm."""
    root = site_root(site)
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10",
         "-t", "1", "-c:v", "libvpx-vp9", str(root / "media" / "film.webm")],
        check=True,
    )  # fmt: skip
    loader = Downloader(_cfg(tmp_path), Known(), threading.Event())
    outcome = loader.download(_item(site, "/media/film.webm", "Video"))
    assert outcome.status == LOADED and outcome.path is not None
    assert outcome.path == tmp_path / "ziel" / "Videos" / "127.0.0.1" / "film.mp4"
    assert outcome.path.read_bytes()[4:8] == b"ftyp"
    assert not list(outcome.path.parent.glob(".*"))  # keine Reste

    missing = Downloader(_cfg(tmp_path, ffmpeg="gibtsnicht-ffmpeg", skip_duplicates=False),
                         Known(), threading.Event())  # fmt: skip
    kept = missing.download(_item(site, "/media/film.webm", "Video"))
    assert kept.status == LOADED and kept.path is not None and kept.path.suffix == ".webm"
    assert "nicht in mp4 umgewandelt" in kept.message
