"""LoadImagesStreams - PySide6-Anwendung.

Aufbau:
    app/gui/main_window.py  MainWindow (Navigation, Theme, Statusleiste)
    app/gui/screens/        ein Screen pro Funktion (QWidget-Subklassen)
    app/gui/widgets/        wiederverwendbare UI-Bausteine
    app/gui/themes/         Hell/Dunkel-Stylesheets (Basis + ein Modul pro Screen)
    app/config.py           alle Einstellungen (config.ini)
    app/scanner.py          Seite durchsuchen
    app/downloader.py       Dateien laden
    app/db/                 Datenbank (benutzte Adressen, geladene Dateien)
    app/debug.py            Debug-Logging
    app/settings.py         Einstellungs-Persistenz (state.ini)

Debug-Ausgabe auf dem Terminal (standardmaessig aus):
    python3 main.py --debug
    LOADIMAGESSTREAMS_DEBUG=1 python3 main.py
"""

from __future__ import annotations

import argparse
import os
import sys

# Variablen, die der Snap-VS-Code an sein Terminal (und damit auch an F5-
# Debug-Starts) vererbt und die auf seine eigenen GTK/GIO-Bibliotheken und
# -Schemas zeigen (Fix aus PY_001.01_FileManipulator, dort Errors.md Nr. 8).
_SNAP_LEAKED_VARS = (
    "GTK_PATH",
    "GTK_EXE_PREFIX",
    "GTK_IM_MODULE_FILE",
    "GSETTINGS_SCHEMA_DIR",
    "GIO_MODULE_DIR",
    "GDK_PIXBUF_MODULE_FILE",
    "GDK_PIXBUF_MODULEDIR",
    "LOCPATH",
)


def clean_snap_environment() -> None:
    """Setzt eine vom Snap-VS-Code vererbte Umgebung auf die des Systems zurück.

    Sonst lädt Qt über diese Variablen GTK-Teile aus dem Snap, die gegen die
    GNOME-Schemas des Systems scheitern ("... does not contain a key named
    'antialiasing'") - GLib bricht dann den ganzen Prozess hart ab. Muss vor
    dem ersten PySide6-Import laufen; außerhalb des Snaps ändert sich nichts.
    """
    orig_data = os.environ.get("XDG_DATA_DIRS_VSCODE_SNAP_ORIG")
    if orig_data is None:
        return
    os.environ["XDG_DATA_DIRS"] = orig_data
    orig_config = os.environ.get("XDG_CONFIG_DIRS_VSCODE_SNAP_ORIG")
    if orig_config is not None:
        os.environ["XDG_CONFIG_DIRS"] = orig_config
    for name in _SNAP_LEAKED_VARS:
        os.environ.pop(name, None)


def clean_frozen_environment() -> None:
    """Gibt gestarteten Fremdprogrammen die Bibliothekspfade des Systems zurück.

    Die PyInstaller-Programmdatei setzt ``LD_LIBRARY_PATH`` auf ihren Ordner
    ``_internal``; geerbt davon scheitern von hier gestartete Programme (z. B.
    der PDF-Betrachter Papers: "libpango-1.0.so.0: failed to map segment").
    Der Dynamic Linker liest die Variable nur beim Programmstart, die App selbst
    ist davon also nicht betroffen. Außerhalb der Programmdatei ändert sich nichts.
    """
    if not getattr(sys, "frozen", False):
        return
    orig = os.environ.get("LD_LIBRARY_PATH_ORIG")
    if orig is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = orig


clean_snap_environment()
clean_frozen_environment()

from app.oscompat import configure_runtime  # noqa: E402 - nur Standardbibliothek

configure_runtime()  # Windows: ohne Konsolenfenster, Ausgaben als UTF-8

from PySide6.QtWidgets import QApplication  # noqa: E402 - erst nach der Bereinigung

from app.debug import configure_logging, env_debug_enabled  # noqa: E402


def parse_args() -> argparse.Namespace:
    """Wertet die Kommandozeilenargumente aus (aktuell nur --debug)."""
    parser = argparse.ArgumentParser(description="LoadImagesStreams")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Ausfuehrliche Debug-Ausgaben auf dem Terminal (siehe app/debug.py)",
    )
    return parser.parse_args()


def main() -> int:
    """Startet Logging, baut QApplication + MainWindow auf und faehrt die Event-Loop."""
    args = parse_args()
    configure_logging(debug=args.debug or env_debug_enabled())

    from app.gui.main_window import MainWindow
    from app.gui.widgets.startup_splash import show_startup_splash
    from app.settings import settings

    app = QApplication(sys.argv)
    app.setApplicationName("LoadImagesStreams")
    # Startfenster bis das Hauptfenster steht (mind. 5 s), mit Datenbank daher
    # der Standardhinweis „Daten werden geladen …“.
    splash = show_startup_splash(
        "LoadImagesStreams",
        dark=settings.get_bool("state.window", "dark"),
    )

    window = MainWindow(on_step=splash.step)
    window.show_initial()
    splash.done(window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
