"""Ablage der Laufzeitdaten außerhalb der Entwicklungsumgebung – in allen MWG-Projekten
gleich (siehe STYLE_CHECKLIST.md „Daten“):

* ``~/Workspace`` enthält nur Code und Dokumentation;
* config.ini (von Hand gepflegt), state.ini (von der App geschrieben) und
  Datenbanken liegen im Datenordner des Projekts, Standard
  ``~/Dataspace/<Projektname>/`` (z. B. ``~/Dataspace/PY_003.03_VideoCatalogue/``).
  Der Projektname steht als ``PROJECT_NAME`` in ``app/__init__.py``;
* der Datenordner ist im Screen „Einstellungen“ änderbar (Gruppe „Datenordner“,
  ``app/gui/widgets/data_dir_setting.py``). Weil er nicht in der config.ini stehen
  kann, die selbst darin liegt, merkt ihn eine Zeigerdatei
  ``~/.config/MWG/dataspace.ini``, unter Windows ``%APPDATA%\\MWG\\dataspace.ini``
  (Abschnitt ``[ordner]``, ein Eintrag je Projekt; fehlt er, gilt der Standard).
  Ein neuer Ort gilt nach einem Neustart;
* die Umgebungsvariable ``MWG_DATASPACE`` ersetzt ``~/Dataspace`` und legt auch die
  Zeigerdatei dorthin – die Tests setzen sie in ``tests/conftest.py`` auf ein
  Wegwerf-Verzeichnis, damit sie nie echte Daten lesen oder schreiben.

Der Ordner wird beim Import angelegt, damit jedes Schreiben (state.ini, neue
Datenbank) ihn vorfindet. Projektunabhängig – dieselbe Datei liegt in jedem Projekt
unter ``app/dataspace.py``.
"""

from __future__ import annotations

import configparser
import os
import shutil
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path

from app import PROJECT_NAME

ENV_VAR = "MWG_DATASPACE"
_SECTION = "ordner"
# Nebendateien einer offenen SQLite-Datenbank – die Kopie per Sicherung enthält sie schon.
_SQLITE_SIDE = ("-wal", "-shm", "-journal")


def dataspace_root() -> Path:
    """Wurzel der Standard-Datenordner: ``$MWG_DATASPACE`` oder ``~/Dataspace``."""
    return Path(os.environ.get(ENV_VAR) or Path.home() / "Dataspace").expanduser()


def pointer_file() -> Path:
    """Zeigerdatei mit den geänderten Datenordnern (siehe Modul-Docstring)."""
    if os.environ.get(ENV_VAR):
        return dataspace_root() / "dataspace.ini"
    if sys.platform == "win32":
        config_home = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
    else:
        config_home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config_home).expanduser() / "MWG" / "dataspace.ini"


def default_data_dir() -> Path:
    """Standard-Datenordner des Projekts: ``~/Dataspace/<Projektname>``."""
    return dataspace_root() / PROJECT_NAME


def _read_pointer() -> configparser.ConfigParser:
    """Inhalt der Zeigerdatei (leer, wenn es sie nicht gibt oder sie unlesbar ist)."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # type: ignore[assignment,method-assign]  # Projektnamen wie sie sind
    try:
        parser.read(pointer_file(), encoding="utf-8")
    except OSError, configparser.Error:
        pass
    return parser


def configured_data_dir() -> Path:
    """Datenordner laut Zeigerdatei, sonst der Standard."""
    raw = _read_pointer().get(_SECTION, PROJECT_NAME, fallback="").strip()
    return resolve(raw) if raw else default_data_dir()


def resolve(raw: str) -> Path:
    """Absoluter Pfad zu einer Eingabe (``~`` = Home-Verzeichnis, leer = Standard)."""
    raw = raw.strip()
    return Path(raw).expanduser().resolve() if raw else default_data_dir()


def display_text(path: Path) -> str:
    """Pfad zum Anzeigen/Eintragen: im Home-Verzeichnis als ``~/…`` (Windows ``~\\…``)."""
    path = path.expanduser()
    home = Path.home()
    if not path.is_relative_to(home):
        return str(path)
    return "~" + os.sep + str(path.relative_to(home))


def set_data_dir(path: Path) -> None:
    """Merkt ``path`` in der Zeigerdatei (atomar); der Standard entfernt den Eintrag.
    Gilt ab dem nächsten Start. ``OSError``, wenn die Datei nicht geschrieben werden kann."""
    parser = _read_pointer()
    if not parser.has_section(_SECTION):
        parser.add_section(_SECTION)
    if path.expanduser().resolve() == default_data_dir().resolve():
        parser.remove_option(_SECTION, PROJECT_NAME)
    else:
        parser.set(_SECTION, PROJECT_NAME, display_text(path))
    target = pointer_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write("# Datenordner der MWG-Projekte, sofern nicht ~/Dataspace/<Projekt>\n")
        f.write("# (von der App geschrieben, siehe app/dataspace.py).\n")
        parser.write(f)
    tmp.replace(target)


def has_data(path: Path) -> bool:
    """True, wenn unter ``path`` schon Dateien liegen."""
    return path.is_dir() and any(p.is_file() for p in path.rglob("*"))


def data_files(path: Path) -> list[Path]:
    """Alle zu kopierenden Dateien unter ``path`` (ohne SQLite-Nebendateien)."""
    return sorted(p for p in path.rglob("*") if p.is_file() and not p.name.endswith(_SQLITE_SIDE))


def copy_data(
    source: Path, target: Path, progress: Callable[[int, int, Path], bool] | None = None
) -> int:
    """Kopiert den Datenordner ``source`` nach ``target`` (der alte bleibt). SQLite-
    Datenbanken werden per Sicherung kopiert – konsistent, auch wenn die App sie gerade
    offen hat. ``progress(erledigt, gesamt, datei)`` darf mit ``False`` abbrechen
    (``InterruptedError``). Vorhandene Dateien am Ziel werden nie überschrieben
    (``FileExistsError``). Liefert die Zahl der kopierten Dateien."""
    files = data_files(source)
    for file in files:
        if (target / file.relative_to(source)).exists():
            raise FileExistsError(str(target / file.relative_to(source)))
    for done, file in enumerate(files):
        if progress is not None and not progress(done, len(files), file):
            raise InterruptedError("abgebrochen")
        dest = target / file.relative_to(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if _is_sqlite(file):
            # as_uri() kodiert Laufwerk, Backslashes und Zeichen wie # ? % korrekt
            src = sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True)
            dst = sqlite3.connect(dest)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            shutil.copystat(file, dest)
        else:
            shutil.copy2(file, dest)
    if progress is not None:
        progress(len(files), len(files), target)
    return len(files)


def _is_sqlite(path: Path) -> bool:
    """True für eine SQLite-Datenbankdatei (am Dateikopf erkannt)."""
    try:
        with path.open("rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


DATA_DIR: Path = configured_data_dir()
DATA_DIR.mkdir(parents=True, exist_ok=True)
