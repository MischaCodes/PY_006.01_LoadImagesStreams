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
    py main.py --debug
    $env:LOADIMAGESSTREAMS_DEBUG = "1"; py main.py
"""

from __future__ import annotations

import argparse
import sys

from app.oscompat import configure_runtime  # noqa: E402 - nur Standardbibliothek

configure_runtime()  # Windows: ohne Konsolenfenster, Ausgaben als UTF-8

from PySide6.QtWidgets import QApplication  # noqa: E402 - erst nach configure_runtime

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
    from app.single_instance import SingleInstance

    guard = SingleInstance("LoadImagesStreams")
    if not guard.claim():
        return 0  # die laufende Instanz wurde nach vorn geholt

    # Startfenster bis das Hauptfenster steht (mind. 5 s), mit Datenbank daher
    # der Standardhinweis „Daten werden geladen …“.
    splash = show_startup_splash(
        "LoadImagesStreams",
        dark=settings.get_bool("state.window", "dark"),
    )

    window = MainWindow(on_step=splash.step)
    window.show_initial()
    guard.set_window(window)
    splash.done(window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
