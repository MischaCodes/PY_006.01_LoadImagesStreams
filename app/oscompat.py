"""Kleine Windows-Hilfen – in allen MWG-Projekten gleich (aus
``PY_000.01_ProjectTemplate/template/`` kopieren, nicht abwandeln). Seit 2026-12-14
laufen die Apps nur noch unter Windows 11.

* ``configure_runtime()`` – Windows-Voreinstellungen, einmal in ``main.py`` aufgerufen.
  Für alle ``subprocess``-Aufrufe der App:
  1. kein Konsolenfenster: sonst bekommt jedes Kindprogramm, das eine
     Konsolenanwendung ist (ffmpeg, ffprobe, yt-dlp …), ein eigenes schwarzes
     Fenster, sobald die App ohne Konsole läuft (PyInstaller-Programmdatei, pythonw);
     ``QProcess`` unterdrückt das Fenster schon selbst;
  2. Textausgaben als UTF-8: mit ``text=True`` läse Python sie sonst im Zeichensatz
     des Systems (cp1252) – Umlaute in Filmtiteln würden verstümmelt oder brächen mit
     ``UnicodeDecodeError`` ab. Wer ``encoding`` selbst angibt (z. B. ``"oem"`` für
     Windows-Systembefehle), behält es.

  Außerdem 3. ``sys.stdout``/``sys.stderr`` nie ``None``: Die Programmdatei ohne
  Konsole (PyInstaller ``--windowed``) hat keine; jede Ausgabe (``print``, uvicorn,
  Logging auf die Konsole) liefe sonst auf einen Fehler. Sie gehen dann ins Leere.
* ``split_command()`` – eine von Hand eingetragene Befehlszeile in Programm und
  Argumente zerlegen; Backslashes in Pfaden bleiben erhalten.
  ``quote_arg()`` ist das Gegenstück zum Zusammensetzen einer solchen Zeile.
* ``detached_kwargs()`` – ``subprocess.Popen``-Argumente für ein Programm, das die
  App überleben soll (eigene Prozessgruppe).

Was nur ein Projekt betrifft (Systembefehle, Geräte, Rechte), gehört nicht hierher,
sondern nach ``app/platform/`` des Projekts. Nur Standardbibliothek.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from typing import Any

# Werte aus der Windows-API
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_NO_WINDOW = 0x08000000


def configure_runtime() -> None:
    """``subprocess.Popen`` (und damit ``run``, ``check_output`` …) startet Programme
    standardmäßig ohne Konsolenfenster und liest Text als UTF-8 (fehlerhafte Bytes
    werden ersetzt); ausdrücklich gesetzte ``creationflags``/``encoding``/``errors``
    bleiben. Fehlende Standardausgaben werden ersetzt (siehe oben). Bei wiederholtem
    Aufruf ändert sich nichts."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    if getattr(subprocess.Popen, "_mwg_windows_defaults", False):
        return
    base: Any = subprocess.Popen

    class _WindowsPopen(base):
        _mwg_windows_defaults = True

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            if not kwargs.get("creationflags"):
                kwargs["creationflags"] = _CREATE_NO_WINDOW
            text = kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("errors")
            if text and not kwargs.get("encoding"):
                kwargs["encoding"] = "utf-8"
                kwargs.setdefault("errors", "replace")
            super().__init__(*args, **kwargs)

    setattr(subprocess, "Popen", _WindowsPopen)  # noqa: B010 - bewusst die Modulklasse ersetzen


def split_command(text: str) -> list[str]:
    """Befehlszeile → Liste wie für ``subprocess``: Leerzeichen trennen, ``"…"`` hält
    zusammen, ``\\`` bleibt stehen (``C:\\Program Files\\…`` in Anführungszeichen).
    ``ValueError`` bei offenem Anführungszeichen."""
    if text.count('"') % 2:
        raise ValueError("Anführungszeichen nicht geschlossen")
    parts = shlex.split(text, posix=False)
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] == '"' else p for p in parts]


def quote_arg(text: str) -> str:
    """Ein Argument so schreiben, dass ``split_command`` es wieder als eines liest: in
    ``"…"``, wenn es Leerzeichen enthält oder leer ist."""
    return f'"{text}"' if not text or any(c.isspace() for c in text) else text


def detached_kwargs() -> dict[str, Any]:
    """Argumente für ``subprocess.Popen``, damit das Programm unabhängig von der App
    weiterläuft (und ein Strg+C im Terminal der App es nicht mit beendet)."""
    return {"creationflags": _CREATE_NEW_PROCESS_GROUP | _CREATE_NO_WINDOW}
