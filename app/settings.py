"""Speichert die zuletzt verwendeten Eingaben je Screen in state.ini.

Beim Beenden der App legt jeder Screen seine aktuellen Eingaben - Ordner,
Suchmuster, Checkboxen usw., *nicht* aber Ergebnislisten - unter einem
eigenen ``[state.*]``-Abschnitt ab (siehe ``MainWindow.closeEvent`` und die
``persist_settings`` / ``_restore_settings`` der Screens). Beim naechsten
Start werden sie wiederhergestellt.

state.ini liegt wie config.ini im Datenordner ``~/Dataspace/<Projektname>/``
(siehe app/dataspace.py), ausserhalb des Repos, und wird bei Bedarf neu angelegt -
so erzeugt ein App-Lauf keine Aenderung an einer versionierten Datei. Der von
Hand gepflegte config.ini-Kopf (siehe app.config) bleibt davon unberuehrt.
"""

from __future__ import annotations

import base64
import binascii
import configparser
import io
import logging
from pathlib import Path

from app.dataspace import DATA_DIR

_STATE_FILE = DATA_DIR / "state.ini"
_HEADER = (
    "# Automatisch gespeicherte Eingaben von LoadImagesStreams - nicht von Hand bearbeiten,\n"
    "# wird beim Beenden der App neu geschrieben (siehe app/settings.py).\n"
    "# Nicht versioniert (.gitignore); Loeschen setzt alle Eingaben zurueck.\n"
)
_log = logging.getLogger("loadimagesstreams")


class _Settings:
    """Liest/schreibt die ``[state.*]``-Abschnitte in state.ini."""

    def __init__(self, path: Path, legacy_path: Path | None = None) -> None:
        """Laedt state.ini von path; fehlt sie, die alten Abschnitte aus legacy_path."""
        self._path = path
        # interpolation=None: Werte (v.a. Pfade) mit '%' werden woertlich behandelt.
        self._parser = configparser.ConfigParser(interpolation=None)
        source = path if path.exists() else legacy_path
        try:
            if source is not None and source.exists():
                self._parser.read(source, encoding="utf-8")
        except (OSError, configparser.Error) as exc:
            _log.warning(
                "%s nicht lesbar (%s), Einstellungen starten leer", (source or path).name, exc
            )
        # Nur [state.*]-Abschnitte gehoeren hierher (z.B. falls legacy_path eine config.ini ist).
        for name in [n for n in self._parser.sections() if not n.startswith("state.")]:
            self._parser.remove_section(name)

    def get(self, section: str, key: str, default: str = "") -> str:
        """Liest einen Text-Wert, faellt bei Fehlen auf default zurueck."""
        return self._parser.get(section, key, fallback=default)

    def get_bool(self, section: str, key: str, default: bool = False) -> bool:
        """Liest einen Wahrheitswert, faellt bei Fehlen/Ungueltigkeit auf default zurueck."""
        try:
            return self._parser.getboolean(section, key, fallback=default)
        except ValueError:
            return default

    def get_int(self, section: str, key: str, default: int) -> int:
        """Liest eine Ganzzahl, faellt bei Fehlen/Ungueltigkeit auf default zurueck."""
        try:
            return self._parser.getint(section, key, fallback=default)
        except ValueError:
            return default

    def get_bytes(self, section: str, key: str) -> bytes | None:
        """Liest einen Base64-codierten Binaerwert (z.B. ``QHeaderView.saveState()``);
        None, falls nicht gesetzt oder nicht dekodierbar."""
        raw = self.get(section, key)
        if not raw:
            return None
        try:
            return base64.b64decode(raw, validate=True)
        except binascii.Error:
            return None

    def set_bytes(self, section: str, key: str, value: bytes) -> None:
        """Setzt einen Binaerwert Base64-codiert (state.ini ist eine Textdatei)."""
        self.set(section, key, base64.b64encode(value).decode("ascii"))

    def set(self, section: str, key: str, value: str | bool | int) -> None:
        """Setzt einen Wert im Speicher (Section wird bei Bedarf angelegt); save() schreibt erst."""
        # bool vor int pruefen: bool ist in Python eine Unterklasse von int.
        text = ("true" if value else "false") if isinstance(value, bool) else str(value)
        if not self._parser.has_section(section):
            self._parser.add_section(section)
        self._parser.set(section, key, text)

    def reset(self) -> None:
        """Loescht alle gespeicherten GUI-Eingaben (alle ``[state.*]``-Abschnitte)
        und schreibt state.ini neu."""
        for name in self._parser.sections():
            self._parser.remove_section(name)
        self.save()

    def save(self) -> None:
        """Schreibt alle ``[state.*]``-Abschnitte nach state.ini."""
        body = io.StringIO()
        self._parser.write(body)
        tail = body.getvalue().strip()  # leer, wenn keine state.*-Abschnitte (z.B. nach reset())
        text = _HEADER + (f"\n{tail}\n" if tail else "")

        try:
            # Ueber eine Temp-Datei schreiben und per replace() atomar ersetzen, damit
            # state.ini bei einem Abbruch mitten im Schreiben nicht beschaedigt wird.
            tmp = self._path.with_name(self._path.name + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(self._path)
        except OSError as exc:
            _log.warning("state.ini konnte nicht gespeichert werden: %s", exc)


settings = _Settings(_STATE_FILE)
