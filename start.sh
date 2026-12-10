#!/usr/bin/env bash
# Startet LoadImagesStreams mit dem projekteigenen venv - unabhaengig davon,
# aus welchem Verzeichnis heraus das Skript aufgerufen wird.
# Zusaetzliche Argumente (z.B. --debug) werden durchgereicht.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
py="$here/.venv/bin/python"

if [[ ! -x "$py" ]]; then
    echo "Kein venv unter $here/.venv gefunden." >&2
    echo "Einmalig einrichten:  python3 -m venv .venv && .venv/bin/pip install PySide6 qtawesome" >&2
    exit 1
fi

exec "$py" "$here/main.py" "$@"
