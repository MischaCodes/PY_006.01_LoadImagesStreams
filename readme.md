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

```powershell
py -m venv .venv
.venv\Scripts\pip install -e . --group dev
```

## Starten

```powershell
.\start.cmd            # oder:  .venv\Scripts\python main.py
.\start.cmd --debug    # ausfuehrliche Debug-Ausgaben + logs\loadimagesstreams_debug.log
```

## Prüfen

```powershell
.venv\Scripts\ruff check .; .venv\Scripts\pyright; .venv\Scripts\pytest
```

## Laufzeitdaten

`config.ini` (alle Einstellungen, vom Screen „Einstellungen“ geschrieben), `state.ini`,
die Datenbank `loadimagesstreams.db` und standardmäßig die geladenen Dateien (`Ablage/`)
liegen im Datenordner `~/Dataspace/PY_006.01_LoadImagesStreams/`. Der Ort ist im Screen
„Einstellungen“ unter „Datenordner“ änderbar.

## Einzelinstanz

Nur eine Instanz je App (app/single_instance.py): ein zweiter Start holt das Fenster der laufenden Instanz nach vorn und beendet sich. Technik: lokaler Server (QLocalServer) je App und Datenordner; `MWG_ALLOW_MULTIPLE=1` schaltet die Sperre ab.
