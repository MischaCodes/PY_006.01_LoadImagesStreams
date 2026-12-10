"""Zentrale, abschaltbare Debug-Logging-Konfiguration.

Standardmaessig aus (nur Warnungen/Fehler auf dem Terminal). Aktivierbar ueber:
  - Kommandozeile:      python3 main.py --debug
  - Umgebungsvariable:  LOADIMAGESSTREAMS_DEBUG=1 python3 main.py

Bei aktivem Debug-Modus wird zusaetzlich zum Terminal in
logs/loadimagesstreams_debug.log geschrieben (bei jedem Start neu, nicht angehaengt) -
jede Zeile wird sofort geflusht, damit bei einem Haenger nichts im Puffer
verloren geht und man die Datei auch dann noch auswerten kann, wenn das
Terminal selbst nicht mehr reagiert.

Gedacht, um bei Haengern/unerwartetem Verhalten nachzuvollziehen, welcher
Schritt gerade laeuft bzw. zuletzt gelaufen ist, bevor es haengen blieb.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_LOGGER_NAME = "loadimagesstreams"
_ENV_VAR = "LOADIMAGESSTREAMS_DEBUG"
LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "loadimagesstreams_debug.log"
_FMT = "%(asctime)s.%(msecs)03d [%(threadName)-11s] %(name)s: %(message)s"
_DATEFMT = "%H:%M:%S"

_debug_enabled = False


def env_debug_enabled() -> bool:
    """Prueft, ob die Umgebungsvariable LOADIMAGESSTREAMS_DEBUG den Debug-Modus einschaltet."""
    return os.environ.get(_ENV_VAR, "").strip().lower() not in ("", "0", "false")


def _make_file_handler() -> logging.FileHandler:
    """Erstellt einen frisch geoeffneten (nicht angehaengten) FileHandler auf LOG_FILE."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter(_FMT, datefmt=_DATEFMT))
    return handler


def configure_logging(*, debug: bool) -> None:
    """Richtet Root-Logger/-Handler ein: Terminal immer, Log-Datei nur bei aktivem Debug-Modus."""
    global _debug_enabled
    _debug_enabled = debug

    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if debug:
        handlers.append(_make_file_handler())

    level = logging.DEBUG if debug else logging.WARNING
    # force=True: verwirft evtl. bereits vorhandene Root-Handler (z.B. von einem
    # frueheren Aufruf oder einer Bibliothek), damit hier immer neu und eindeutig
    # konfiguriert wird statt zusaetzliche Handler anzuhaeufen.
    logging.basicConfig(level=level, format=_FMT, datefmt=_DATEFMT, handlers=handlers, force=True)

    if debug:
        get_logger().debug("Debug-Logging aktiviert. Log-Datei: %s", LOG_FILE)


def reset_log_file(label: str = "") -> None:
    """Leert die Log-Datei erneut (z.B. bei jedem neuen Vorgang), damit sie
    immer nur den zuletzt gestarteten Vorgang zeigt. No-op, wenn Debug-Logging
    nicht aktiv ist."""
    if not _debug_enabled:
        return
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            # Handler erst schliessen (Datei-Handle freigeben), dann entfernen -
            # sonst bleibt die alte Datei offen/gesperrt, waehrend schon eine neue
            # angelegt wird.
            handler.close()
            root.removeHandler(handler)
    root.addHandler(_make_file_handler())
    if label:
        get_logger().debug("=== %s ===", label)


def get_logger(name: str = "") -> logging.Logger:
    """Liefert einen Logger unter dem App-Namensraum, optional mit Unter-Namen."""
    return logging.getLogger(f"{_LOGGER_NAME}.{name}" if name else _LOGGER_NAME)


@contextmanager
def log_duration(logger: logging.Logger, label: str) -> Iterator[None]:
    """Loggt Start/Ende eines Blocks inkl. Dauer - nuetzlich, um zu sehen,
    welcher Schritt ungewoehnlich lange braucht (bzw. nie zurueckkommt)."""
    start = time.monotonic()
    logger.debug("%s: gestartet", label)
    try:
        yield
    finally:
        logger.debug("%s: fertig nach %.3fs", label, time.monotonic() - start)
