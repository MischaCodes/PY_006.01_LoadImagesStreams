# LoadImagesStreams

Durchsucht eine Webseite (auf Wunsch die Seiten 1 bis n einer Galerie über `page=`) nach
frei abrufbaren Bildern, Videos, Audiodateien und Streams und lädt die ausgewählten in einen
Ordner, getrennt nach Bildern, Videos (immer als mp4) und Audio. Benutzte Adressen und
geladene Dateien stehen in einer Datenbank, Duplikate werden nicht erneut gespeichert. Im
Verlauf lassen sich geladene Dateien als Liste oder Vorschaubilder ansehen, umbenennen und
löschen. PySide6-Desktop-App auf Basis der MWG-GUI-Vorlage.

Optional: `ffmpeg` (Streams `.m3u8`/`.mpd`, Umwandlung nach mp4, Vorschaubilder von Videos)
und `yt-dlp` (per Skript eingebettete Videos).

- Pflichtenheft: [Pflichtenheft.md](Pflichtenheft.md)
- Entwurf (Architektur & GUI): [Entwurf.md](Entwurf.md)
- Bekannte Fehler: [Errors.md](Errors.md)

## Einrichten

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\pip install -e . --group dev
```

Linux:

```bash
python3 -m venv .venv
.venv/bin/pip install -e . --group dev
```

## Starten

Windows (PowerShell):

```powershell
.\start.cmd            # oder:  .venv\Scripts\python main.py
.\start.cmd --debug    # ausfuehrliche Debug-Ausgaben + logs\loadimagesstreams_debug.log
```

Linux:

```bash
./start.sh            # oder:  .venv/bin/python main.py
./start.sh --debug    # ausfuehrliche Debug-Ausgaben + logs/loadimagesstreams_debug.log
```

## Prüfen

Windows (PowerShell):

```powershell
.venv\Scripts\ruff check .; .venv\Scripts\pyright; .venv\Scripts\pytest
```

Linux:

```bash
.venv/bin/ruff check . && .venv/bin/pyright && .venv/bin/pytest
```

## Laufzeitdaten

`config.ini` (alle Einstellungen, vom Screen „Einstellungen“ geschrieben), `state.ini`,
die Datenbank `loadimagesstreams.db` und standardmäßig die geladenen Dateien (`Ablage/`)
liegen im Datenordner `~/Dataspace/PY_006.01_LoadImagesStreams/`. Der Ort ist im Screen
„Einstellungen“ unter „Datenordner“ änderbar.
