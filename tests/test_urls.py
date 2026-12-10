"""Adressen normalisieren, Seitenbereich, Dateinamen."""

from __future__ import annotations

from app import urls


def test_normalize_makes_duplicates_equal() -> None:
    """Schreibvarianten derselben Adresse ergeben denselben Text (Duplikat-Ausschluss)."""
    variants = [
        "example.org",
        "https://EXAMPLE.org",
        "  https://example.org:443/  ",
        "https://example.org/#oben",
    ]
    assert {urls.normalize(v) for v in variants} == {"https://example.org/"}
    assert urls.normalize("http://example.org:8080/A?b=C") == "http://example.org:8080/A?b=C"


def test_with_page_sets_or_replaces_parameter() -> None:
    """page= wird ergänzt bzw. ersetzt, „{page}“ ersetzt."""
    assert urls.with_page("https://x.org/g?q=a", "page", 3) == "https://x.org/g?q=a&page=3"
    assert urls.with_page("https://x.org/g?page=9&q=a", "page", 2) == "https://x.org/g?q=a&page=2"
    assert urls.with_page("https://x.org/p/{page}/", "page", 5) == "https://x.org/p/5/"
    assert urls.page_urls("https://x.org/", "p", 1, 3) == [
        "https://x.org/?p=1",
        "https://x.org/?p=2",
        "https://x.org/?p=3",
    ]


def test_file_names() -> None:
    """Dateiname aus der Adresse, unerlaubte Zeichen ersetzt."""
    assert urls.file_name("https://x.org/a/Bild%20eins.JPG?x=1") == "Bild eins.JPG"
    assert urls.file_name("https://x.org/") == "datei"
    assert urls.safe_name("a:b*c?.png") == "a_b_c_.png"
    # unter Windows reservierte Gerätenamen, auch mit Endung und klein geschrieben
    assert urls.safe_name("con.jpg") == "_con.jpg"
    assert urls.safe_name("NUL") == "_NUL"
    assert urls.safe_name("com1.tar.gz") == "_com1.tar.gz"
    assert urls.safe_name("console.jpg") == "console.jpg"
    assert urls.extension("https://x.org/live/index.M3U8?t=1") == "m3u8"
