"""Zugriff auf die Datenbank – kein SQL außerhalb dieses Moduls.

Benutzte Seiten-URLs und geladene Dateien stehen je Adresse genau einmal in der
Datenbank (``UNIQUE``). Eine erneute Suche bzw. ein erneuter Download aktualisiert
den vorhandenen Eintrag (``ON CONFLICT … DO UPDATE``), statt einen zweiten anzulegen
(/F12/, /F50/). Schreibende Methoden laufen je als eine Transaktion.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime


def _now() -> str:
    """Aktueller Zeitpunkt als ISO-8601-Text in UTC (Sekunden)."""
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class PageRow:
    """Eine benutzte Seite samt Anzahl der von ihr geladenen Dateien."""

    id: int
    url: str
    title: str
    first_used: str
    last_used: str
    searches: int
    found: int
    downloads: int


@dataclass(frozen=True)
class DownloadRow:
    """Eine geladene Datei."""

    id: int
    url: str
    kind: str
    file_path: str
    size: int
    loaded_at: str


class Repository:
    """Seiten und Downloads (siehe Modul-Docstring)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Arbeitet auf einer mit ``database.connect`` geöffneten Verbindung."""
        self.conn = conn

    # ------------------------------------------------------------ Seiten
    def record_page(self, url: str, title: str = "", found: int = 0) -> int:
        """Merkt sich eine benutzte Seiten-URL (schon normalisiert); gibt es sie schon,
        werden nur Zeitpunkt, Zähler, Titel und Trefferzahl aktualisiert. Liefert die ID."""
        now = _now()
        with self.conn:
            row = self.conn.execute(
                """
                INSERT INTO pages (url, title, first_used, last_used, searches, found)
                VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(url) DO UPDATE SET
                    last_used = excluded.last_used,
                    searches  = pages.searches + 1,
                    title     = CASE WHEN excluded.title <> '' THEN excluded.title
                                     ELSE pages.title END,
                    found     = excluded.found
                RETURNING id
                """,
                (url, title, now, now, found),
            ).fetchone()
        return int(row[0])

    def pages(self) -> list[PageRow]:
        """Alle benutzten Seiten, zuletzt benutzte zuerst."""
        rows = self.conn.execute(
            """
            SELECT p.*, (SELECT COUNT(*) FROM downloads d WHERE d.page_id = p.id) AS downloads
            FROM pages p ORDER BY p.last_used DESC, p.id DESC
            """
        ).fetchall()
        return [
            PageRow(
                r["id"],
                r["url"],
                r["title"],
                r["first_used"],
                r["last_used"],
                r["searches"],
                r["found"],
                r["downloads"],
            )  # fmt: skip
            for r in rows
        ]

    def page_urls(self, limit: int = 200) -> list[str]:
        """Zuletzt benutzte Seiten-URLs (für die Auswahlliste im Screen „Laden“)."""
        rows = self.conn.execute(
            "SELECT url FROM pages ORDER BY last_used DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [r[0] for r in rows]

    def page_id(self, url: str) -> int | None:
        """ID einer Seite oder None."""
        row = self.conn.execute("SELECT id FROM pages WHERE url = ?", (url,)).fetchone()
        return None if row is None else int(row[0])

    def delete_pages(self, ids: list[int]) -> None:
        """Entfernt Seiten aus dem Verlauf; ihre Downloads bleiben (ohne Seite) erhalten,
        damit sie weiter als Duplikat erkannt werden."""
        with self.conn:
            self.conn.executemany("DELETE FROM pages WHERE id = ?", [(i,) for i in ids])

    # ------------------------------------------------------------ Downloads
    def record_download(
        self,
        url: str,
        page_id: int | None,
        kind: str,
        file_path: str,
        size: int,
        sha256: str,
    ) -> None:
        """Merkt sich eine geladene Datei; eine schon bekannte Adresse wird aktualisiert."""
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO downloads (url, page_id, kind, file_path, size, sha256, loaded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    page_id = COALESCE(excluded.page_id, downloads.page_id),
                    kind = excluded.kind, file_path = excluded.file_path,
                    size = excluded.size, sha256 = excluded.sha256,
                    loaded_at = excluded.loaded_at
                """,
                (url, page_id, kind, file_path, size, sha256, _now()),
            )

    def downloads(self, page_id: int) -> list[DownloadRow]:
        """Von einer Seite geladene Dateien, neueste zuerst."""
        rows = self.conn.execute(
            "SELECT * FROM downloads WHERE page_id = ? ORDER BY loaded_at DESC, id DESC",
            (page_id,),
        ).fetchall()
        return [
            DownloadRow(r["id"], r["url"], r["kind"], r["file_path"], r["size"], r["loaded_at"])
            for r in rows
        ]

    def known_urls(self) -> set[str]:
        """Adressen aller schon geladenen Dateien."""
        return {r[0] for r in self.conn.execute("SELECT url FROM downloads")}

    def known_hashes(self) -> dict[str, str]:
        """Prüfsumme -> Speicherort aller schon geladenen Dateien."""
        return {
            r[0]: r[1]
            for r in self.conn.execute("SELECT sha256, file_path FROM downloads WHERE sha256 <> ''")
        }

    def forget_downloads(self, urls: list[str]) -> None:
        """Vergisst Downloads (z. B. Datei gelöscht und soll neu geladen werden)."""
        with self.conn:
            self.conn.executemany("DELETE FROM downloads WHERE url = ?", [(u,) for u in urls])

    def rename_download(self, download_id: int, file_path: str) -> None:
        """Neuer Speicherort einer geladenen Datei (umbenannt im Screen „Verlauf“)."""
        with self.conn:
            self.conn.execute(
                "UPDATE downloads SET file_path = ? WHERE id = ?", (file_path, download_id)
            )

    def delete_downloads(self, ids: list[int]) -> None:
        """Entfernt geladene Dateien aus der Datenbank (Datei im Screen „Verlauf“
        gelöscht). Sie gelten danach nicht mehr als schon geladen."""
        with self.conn:
            self.conn.executemany("DELETE FROM downloads WHERE id = ?", [(i,) for i in ids])
