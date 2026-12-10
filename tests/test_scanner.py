"""Suche gegen den lokalen Testserver."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app import config, urls
from app.scanner import ScanError, license_from_url, scan


def _cfg(**changes: object) -> config.Config:
    """Standardwerte ohne yt-dlp und robots-Abfrage (Testserver)."""
    return replace(config.defaults(), use_ytdlp=False, **changes)  # type: ignore[arg-type]


def test_scan_finds_media(site: str) -> None:
    """Bilder (auch srcset, og:image, poster), Video, Audio und Stream aus dem Skript;
    1×1-Pixel wird anhand der HTML-Größe ausgelassen."""
    result = scan(f"{site}/gallery.html", _cfg())
    found = {urls.file_name(i.url): i for i in result.items}
    assert result.title == "Galerie 1"
    assert {"big1.png", "og.png", "poster.png", "clip.mp4", "song.mp3", "index.m3u8"} <= set(found)
    assert "pixel.png" not in found
    assert result.skipped_small == 1
    assert found["clip.mp4"].kind == "Video"
    assert found["song.mp3"].kind == "Audio"
    assert found["index.m3u8"].kind == "Stream"
    assert found["index.m3u8"].via == "ffmpeg"
    assert found["big1.png"].license == "CC BY-SA 4.0"
    assert found["big1.png"].text == "Großes Bild 1"


def test_scan_page_range_and_depth(site: str) -> None:
    """Seitenbereich page=1..3 findet die Bilder aller drei Seiten; Tiefe 1 folgt Links."""
    base = f"{site}/gallery.html"
    pages = urls.page_urls(base, "page", 1, 3)
    result = scan(base, _cfg(), pages=pages)
    names = {urls.file_name(i.url) for i in result.items}
    assert {"big1.png", "big2.png", "big3.png"} <= names
    assert len(result.pages) == 3
    deep = scan(base, _cfg(depth=1))
    assert any(p.endswith("seite2.html") for p in deep.pages)
    assert not deep.limits


def test_scan_reports_page_limit(site: str) -> None:
    """Bleiben wegen „Max. Seiten“ verlinkte Seiten liegen, meldet die Suche das."""
    result = scan(f"{site}/gallery.html", _cfg(depth=1, max_pages=1))
    assert len(result.pages) == 1
    assert len(result.limits) == 1 and "Max. Seiten" in result.limits[0]


def test_scan_error_and_license_names(site: str) -> None:
    """Nicht erreichbare Startseite wirft ScanError; Lizenz-Kurznamen."""
    with pytest.raises(ScanError):
        scan(f"{site}/gibtsnicht.html", _cfg())
    assert license_from_url("https://creativecommons.org/publicdomain/zero/1.0/") == "CC0 1.0"
    assert license_from_url("https://creativecommons.org/licenses/by/3.0/de/") == "CC BY 3.0"
