"""Datenbankverbindung und Schema-Migrationen.

Wie in den Schwesterprojekten: Die Schema-Version steht in ``PRAGMA user_version``,
``MIGRATIONS`` ist eine geordnete Liste, beim Öffnen werden alle Schritte über der
aktuellen Version angewendet. Eine Schemaänderung = neue Funktion
``_migration_00N_...`` plus Eintrag in ``MIGRATIONS``. ``schema.sql`` bleibt der
Stand von Version 1.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

from app import config

_SCHEMA_V1 = Path(__file__).with_name("schema.sql")


def _migration_001_initial(conn: sqlite3.Connection) -> None:
    """Legt das Ausgangsschema aus ``schema.sql`` an."""
    conn.executescript(_SCHEMA_V1.read_text(encoding="utf-8"))


MIGRATIONS: list[tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, _migration_001_initial),
]


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Öffnet (bzw. erzeugt) die Datenbank und bringt das Schema auf den neuesten Stand.

    ``db_path`` überschreibt ``config.DB_PATH`` – Tests übergeben hier eine
    temporäre Datei bzw. ``:memory:``, nie die echte Datenbank (/E30/).
    ``check_same_thread=False``: Die Download-Threads melden ihre Ergebnisse über
    Qt-Signale an den GUI-Thread, geschrieben wird trotzdem nur dort.
    """
    path = db_path or config.DB_PATH
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    _apply_migrations(conn)
    return conn


def _apply_migrations(conn: sqlite3.Connection) -> None:
    """Wendet alle Migrationen über der aktuellen ``PRAGMA user_version`` der Reihe nach an."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, migrate in MIGRATIONS:
        if version > current:
            migrate(conn)
            conn.execute(f"PRAGMA user_version = {version}")
            conn.commit()
