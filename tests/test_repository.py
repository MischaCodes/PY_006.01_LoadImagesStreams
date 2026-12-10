"""Datenbank: benutzte Adressen und Downloads je genau einmal."""

from __future__ import annotations

from app.db.database import connect
from app.db.repository import Repository


def test_pages_have_no_duplicates() -> None:
    """Eine erneute Suche zählt hoch, legt aber keinen zweiten Eintrag an."""
    repo = Repository(connect(":memory:"))
    first = repo.record_page("https://x.org/", "X", 3)
    again = repo.record_page("https://x.org/", "", 5)
    repo.record_page("https://y.org/", "Y")
    assert first == again
    pages = repo.pages()
    assert [p.url for p in pages] == ["https://y.org/", "https://x.org/"]
    x = pages[1]
    assert (x.searches, x.title, x.found) == (2, "X", 5)


def test_downloads_unique_and_survive_page_delete() -> None:
    """Downloads je Adresse einmal; nach Löschen der Seite bleiben sie als Duplikat bekannt."""
    repo = Repository(connect(":memory:"))
    page = repo.record_page("https://x.org/")
    repo.record_download("https://x.org/a.png", page, "Bild", "/tmp/a.png", 10, "abc")
    repo.record_download("https://x.org/a.png", page, "Bild", "/tmp/a-2.png", 10, "abc")
    assert len(repo.downloads(page)) == 1
    assert repo.downloads(page)[0].file_path == "/tmp/a-2.png"
    assert repo.pages()[0].downloads == 1
    repo.delete_pages([page])
    assert repo.pages() == []
    assert repo.known_urls() == {"https://x.org/a.png"}
    assert repo.known_hashes() == {"abc": "/tmp/a-2.png"}


def test_rename_and_delete_downloads() -> None:
    """Umbenennen ändert den Pfad, Löschen nimmt die Datei aus „schon geladen“."""
    repo = Repository(connect(":memory:"))
    page = repo.record_page("https://x.org/")
    repo.record_download("https://x.org/a.png", page, "Bild", "/tmp/a.png", 10, "abc")
    repo.record_download("https://x.org/b.png", page, "Bild", "/tmp/b.png", 10, "def")
    a, b = sorted(repo.downloads(page), key=lambda d: d.url)
    repo.rename_download(a.id, "/tmp/neu.png")
    repo.delete_downloads([b.id])
    assert [d.file_path for d in repo.downloads(page)] == ["/tmp/neu.png"]
    assert repo.known_urls() == {"https://x.org/a.png"}
