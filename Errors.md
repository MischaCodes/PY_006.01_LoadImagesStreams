# Bekannte Fehler und ihre Behebung

Chronologische Liste aller bisher gefundenen und behobenen Fehler in
LoadImagesStreams. Neue Einträge oben anfügen (neuester zuerst).

Format je Eintrag: Überschrift mit fortlaufender Nummer (absteigend) und
Kurztitel, dann **Datum**, **Schweregrad**, ggf. **Commit**/**Version** und
**Dateien**, gefolgt von **Symptom**, **Ursache**, **Behebung** – siehe die
Geschwisterprojekte (z. B. `PY_002.01_ToolBox/Errors.md`) als Vorbild.

---

## 2. Viele Downloads scheitern mit „HTTP Error 429“

**Datum:** 2026-12-01
**Schweregrad:** mittel
**Version:** 1.1 → 1.2
**Dateien:** `app/downloader.py`, `app/config.py`, `app/gui/screens/settings_screen.py`

**Symptom:** Bei Wikimedia Commons (`Category:Cats`) endeten 163 von 285 Downloads mit
„Fehler: HTTP Error 429: Too many requests“.

**Ursache:** Der Server begrenzt die Zahl der Abrufe je Zeitspanne. Vier gleichzeitige
Downloads ohne Pause überschreiten die Grenze, und eine abgewiesene Datei wurde nicht erneut
versucht.

**Behebung:** Bei HTTP 429 und 503 wartet der Download die vom Server genannte Zeit
(`Retry-After`), sonst 2, 4, 8 … s (höchstens 60 s), und versucht es erneut. Die Zahl der
Versuche ist in den Einstellungen unter „Netz → Wiederholungen“ einstellbar (Standard 4).
Die Statusspalte zeigt „Server überlastet, Versuch n in x s“. Test: `test_retry_after_overload`.

## 1. Programm reagiert nach „Herunterladen“ nicht mehr

**Datum:** 2026-12-01
**Schweregrad:** hoch
**Version:** 1.1 → 1.2
**Dateien:** `app/gui/screens/load_screen.py`, `app/jobs.py`

**Symptom:** Gleich nach dem Klick auf „Herunterladen“ meldete der Desktop
„LoadImagesStreams is not responding“.

**Ursache:** Jede Änderung einer Statuszelle („37 %“) löste `itemChanged` aus. Der Handler
zählte die angehakten Zeilen über die ganze Liste, sperrte alle Haken neu und las dabei
`config.ini` von der Platte. Fortschritt kam je 64-KB-Block, bei vier parallelen Downloads
also hunderte Male je Sekunde. Der Aufwand wuchs mit Zeilenzahl mal Meldungen, die
Ereignisschleife kam nicht mehr nach.

**Behebung:** `itemChanged` zählt nur noch bei Änderungen in der Haken-Spalte. Haken werden
nur beim Wechsel von bedienbar zu gesperrt umgestellt, der Zielordner nicht mehr bei jeder
Meldung neu aus `config.ini` gelesen. Fortschritt meldet `DownloadJob` je Datei höchstens
alle 0,25 s. Messung mit 2000 Dateien vom lokalen Server: 1,2 s Gesamtdauer, längste Pause
der Oberfläche 0,04 s. Test: `test_status_updates_stay_cheap`.
