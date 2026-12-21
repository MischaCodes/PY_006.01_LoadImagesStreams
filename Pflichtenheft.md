# Pflichtenheft – LoadImagesStreams

| Feld | Wert |
|---|---|
| **Projekt** | LoadImagesStreams |
| **Dokumenttyp** | Pflichtenheft |
| **Version** | 1.5 |
| **Datum** | 2026-12-10 |
| **Autor** | Michael Woog |
| **Status** | umgesetzt |

**Produkt:** Desktop-App, die eine Webseite (auf Wunsch mehrere Seiten einer Galerie)
nach frei abrufbaren Bildern, Videos, Audiodateien und Streams durchsucht und die
ausgewählten Dateien in einem Ordner ablegt.
**Sprache des Produkts:** durchgängig Deutsch (Oberfläche, Meldungen, Dokumentation).

Dieses Pflichtenheft beschreibt den geforderten bzw. umgesetzten Funktions-
und Leistungsumfang von LoadImagesStreams. Der erste Entwurf steht in
[Entwurf.md](Entwurf.md), behobene Fehler in [Errors.md](Errors.md).
Gliederung nach dem gemeinsamen Schema der MWG-Python-Geschwisterprojekte
(siehe `PY_000.01_ProjectTemplate/STYLE_CHECKLIST.md`). Anforderungen sind
mit **M** (Muss – zwingend), **S** (Soll – wichtig, vorgesehen) oder **K**
(Kann – optional, spätere Ausbaustufe) priorisiert.

---

## 1. Zielbestimmung

### 1.0 Ausgangsanforderung

Wortlaut der Aufgabe (ursprünglich `Aufgabe.txt`, am 2026-12-01 hierher übernommen):

> Aus einer URL sollen freie Bilder und Streams heruntergeladen werden. Dabei ist die URL
> anzugeben und das Programm sucht nach Auswahl die entsprechenden Files zusammen und legt
> sie ab. Alle Einstellungen sind editierbar.

Ergänzungen des Auftraggebers vom selben Tag (Sperre und Statuszeile nach dem ersten Test in Version 1.1, Entfernen aus der Liste in Version 1.2, die letzten vier Punkte in Version 1.3):

- Die benutzten URLs sind in einer Datenbank abzulegen, Duplikate sind auszuschließen.
- Da Bilder meist über `…page=nummer` aufgerufen werden, ist eine Seite von 1 bis zu einer
  Höchstnummer eingebbar.
- Der Standard-Ablageordner liegt im Datenordner unter `~/Dataspace`.
- Das Programm wird in das Rollout (`PY_000.11_RollOut`) aufgenommen.
- Beim Herunterladen sind alle weiteren Eingaben zu sperren (/F42/).
- Über alle Tätigkeiten ist in der Statuszeile eine Info auszugeben (/B40/).
- Aus der Liste sind die Einträge löschbar, nicht nur einzeln, sondern auch in Masse, und
  zwar wie in den anderen Programmen (/F41/).
- Der Status ist beim erneuten Herunterladen zu löschen und muss einzeln ausblendbar sein
  (/F43/).
- Im Verlauf muss Umbenennen und Löschen möglich sein, die Dateien sind zwischen Liste und
  Vorschaubildern umschaltbar (/F15/, /F17/).
- Werden die Höchstwerte der Einstellungen erreicht, ist das zu melden (/F25/).
- Gefundene Videos sind immer als mp4 abzulegen. Bilder und Filme sind getrennt abzulegen,
  einstellbar in den Einstellungen (/F45/, /F53/).

Auslegung und Abweichungen:

- „Frei“ heißt hier frei abrufbar, also ohne Anmeldung, Bezahlschranke oder Kopierschutz.
  Ob eine Datei auch rechtlich frei verwendbar ist, kann das Programm nicht entscheiden. Es
  zeigt aber eine Lizenzangabe der Seite (Creative Commons, `rel="license"`) als Hinweis an
  (/F32/). Die Verantwortung für die Nutzung bleibt beim Anwender.
- Duplikate werden nicht nur bei den Seiten-URLs ausgeschlossen, sondern auch bei den
  Dateien (gleiche Adresse oder gleicher Inhalt per SHA-256, /F50/). Wer dieselbe Galerie
  erneut durchsucht, lädt so nur die neuen Bilder.
- Streams (HLS/DASH) setzt ffmpeg ohne Neukodierung zu einer Videodatei zusammen.
  Videos, die erst per Skript in die Seite kommen, findet auf Wunsch yt-dlp (/F30/).
- „Status einzeln ausblendbar“ ist als Leeren der Statusspalte für markierte Zeilen
  umgesetzt (/F43/), „Umbenennung, Löschen“ im Verlauf als Umbenennen und Löschen der
  geladenen Dateien (/F17/). Gelöschte Dateien kommen in den Papierkorb und verschwinden aus
  der Datenbank, eine spätere Suche bietet sie also wieder an.
- Neben Bildern und Filmen bekommt auch Audio einen eigenen Ordner. Streams gehören zu den
  Filmen. Jeder Ordner ist ein Name im Zielordner oder ein voller Pfad.
- Videos packt ffmpeg nach mp4 um, ohne Neukodierung. Nur wenn das scheitert, wird neu
  kodiert (H.264/AAC). Ohne ffmpeg bleibt das Original und die Statusspalte sagt warum.
  Die frühere Auswahl „Format für Streams“ (mp4/mkv) entfällt.

### 1.1 Musskriterien

| Nr. | Kriterium |
|-----|-----------|
| /Z10/ | Eine Seiten-URL eingeben und die Seite nach Bildern, Videos, Audiodateien und Streams durchsuchen. |
| /Z20/ | Einen Seitenbereich (Seitennummer von 1 bis zu einer einstellbaren Höchstnummer) in einem Lauf durchsuchen. |
| /Z30/ | Die Funde in einer Liste zur Auswahl anbieten und die ausgewählten in einen Ordner herunterladen. |
| /Z40/ | Benutzte URLs in einer Datenbank speichern, jede genau einmal. |
| /Z50/ | Alle Einstellungen im Programm änderbar. |

### 1.2 Sollkriterien

| Nr. | Kriterium |
|-----|-----------|
| /Z100/ | Schon geladene Dateien werden erkannt und nicht erneut gespeichert. |
| /Z110/ | Kleine Bilder (Symbole, Zähl-Pixel) werden ausgefiltert. |
| /Z120/ | Verlauf der benutzten Seiten mit den jeweils geladenen Dateien. |
| /Z130/ | Rollout als PyInstaller-Programmdatei. |

### 1.3 Kannkriterien

| Nr. | Kriterium |
|-----|-----------|
| /Z200/ | Vorschau eines Bildes in der Fundliste (im Verlauf umgesetzt, /F15/). |
| /Z210/ | Seitenzahl einer Galerie automatisch erkennen (Link „weiter“ folgen, bis keine Seite mehr kommt). |

### 1.4 Abgrenzungskriterien

| Nr. | Kriterium |
|-----|-----------|
| /Z300/ | Kein Umgehen von Anmeldung, Bezahlschranke oder Kopierschutz (DRM). |
| /Z310/ | Keine rechtliche Prüfung der Nutzungsrechte, die Lizenzangabe ist nur ein Hinweis. |
| /Z320/ | Kein Ausführen von JavaScript im Programm selbst. Per Skript nachgeladene Videos findet nur yt-dlp. |

---

## 2. Produkteinsatz

### 2.1 Anwendungsbereiche
Sammeln von Bildern und Videos aus frei zugänglichen Quellen, z. B. Wikimedia Commons,
Bildergalerien mit mehreren Seiten oder Seiten mit eingebetteten Videos.

### 2.2 Zielgruppen
Einzelanwender am eigenen Rechner.

### 2.3 Betriebsbedingungen
Desktop-Betrieb, interaktiv, mit Internetzugang. Läuft unter Windows 11 und Linux
aus demselben Quellbaum (PySide6/Qt, Systemunterschiede in `app/oscompat.py`). Für
Streams wird ffmpeg, für eingebettete Videos yt-dlp gebraucht (beide optional, Pfad
in den Einstellungen).

---

## 3. Produktübersicht

Ein Hauptfenster mit Navigationsleiste und drei Screens. Im Screen „Laden“ wird die
Adresse eingegeben (oder aus den benutzten Adressen gewählt), wahlweise mit Seitenbereich.
„Durchsuchen“ füllt die Fundliste, „Herunterladen“ lädt die angehakten Zeilen. Der Screen
„Verlauf“ zeigt alle benutzten Seiten aus der Datenbank und die von ihnen geladenen
Dateien. Im Screen „Einstellungen“ stehen alle Parameter.

Suche und Download laufen in Hintergrund-Threads. Die Datenbank wird nur im GUI-Thread
beschrieben.

---

## 4. Produktfunktionen

### 4.1 Adresse und Verlauf

| Nr. | Prio | Anforderung |
|-----|---|-------------|
| /F10/ | M | Adresse als Text eingeben oder aus der Liste der benutzten Adressen wählen (zuletzt benutzte zuerst). Enter oder „Durchsuchen“ startet die Suche, Strg+L springt in die Adresszeile. |
| /F12/ | M | Die Adresse wird vor dem Speichern normalisiert (Schema `https://` ergänzt, Schema und Host klein, Standard-Port und Anker entfernt). Jede normalisierte Adresse steht genau einmal in der Datenbank (`UNIQUE`). Eine erneute Suche erhöht nur Zähler und Zeitpunkt. |
| /F14/ | S | Screen „Verlauf“ mit Titel, Adresse, erster und letzter Suche, Anzahl Suchen, Funden und geladenen Dateien. Darunter die von der markierten Seite geladenen Dateien. „Erneut durchsuchen“ (auch Doppelklick), „Im Browser öffnen“, „Aus dem Verlauf löschen …“ (mit Rückfrage). |
| /F15/ | S | Die Dateien im Verlauf lassen sich als Liste oder als Vorschaubilder (160 Pixel) zeigen, Knopf „Vorschaubilder“/„Liste“, gemerkt in `state.ini`. Bilder werden verkleinert gelesen, Videos und Streams liefern ein Standbild über ffmpeg, Audio ein Symbol. Die Vorschaubilder entstehen im Hintergrund. |
| /F16/ | M | Seitenbereich: Haken „Seiten“, Felder „von“ und „bis“ (1 bis zur eingestellten Höchstnummer, Standard 100). Für jede Nummer wird der Abfrage-Parameter (Standard `page`) gesetzt bzw. ergänzt. Steht `{page}` in der Adresse, wird stattdessen das ersetzt (z. B. `…/page/{page}/`). Gespeichert wird die eingegebene Adresse. |
| /F17/ | S | Im Verlauf lassen sich geladene Dateien umbenennen („Umbenennen …“, F2, Endung wird ergänzt, wenn sie fehlt, vorhandener Name wird abgelehnt) und löschen („Löschen (n) …“, Entf, Rückfrage mit bis zu zehn Namen). Beides wirkt auf Platte und Datenbank, gelöschte Dateien kommen in den Papierkorb. Markieren wie in /F41/, in Liste und Vorschau. |

### 4.2 Suche

| Nr. | Prio | Anforderung |
|-----|---|-------------|
| /F20/ | M | Gefunden werden `<img>` (`src`, größte Variante aus `srcset`, Lazy-Loading-Attribute), `<picture><source>`, `<video>`/`<audio>` samt `<source>` und `poster`, Links auf Dateien mit bekannter Endung, Open-Graph-/Twitter-Angaben sowie absolute Adressen von Videos, Audio und Streams im Skript- und JSON-Text. |
| /F22/ | M | Die Art (Bild, Video, Audio, Stream) ergibt sich aus der Endung, sonst aus dem HTML-Element. Die Endungslisten sind einstellbar. |
| /F24/ | S | Linktiefe 0–3: verlinkte Seiten derselben Domain werden mit durchsucht, höchstens „Max. Seiten“ je Suche. Ein gewählter Seitenbereich wird immer ganz abgerufen. |
| /F25/ | S | Erreichte Höchstwerte der Einstellungen werden gemeldet: Bleiben wegen „Max. Seiten“ verlinkte Seiten undurchsucht, nennt eine Meldung nach der Suche die Anzahl. Eine Seitennummer über „Höchste Seitennummer“ wird auf diese gesetzt und in der Statuszeile gemeldet, der Hinweis neben dem Seitenbereich nennt den Höchstwert. Sind die „Wiederholungen“ bei HTTP 429/503 aufgebraucht, sagt das die Statusspalte. |
| /F26/ | S | robots.txt wird beachtet (abschaltbar). Verbietet sie die Startseite, bricht die Suche mit Meldung ab. |
| /F28/ | S | Bilder, deren Breite oder Höhe laut HTML-Attribut unter der Mindestgröße liegt, werden schon bei der Suche ausgelassen (Anzahl in der Meldung). |
| /F30/ | S | Auf Wunsch fragt yt-dlp jede Startseite nach eingebetteten Videos. Diese erscheinen als „Video (yt-dlp)“. |
| /F32/ | S | Lizenzangabe der Seite (`rel="license"` oder Link auf creativecommons.org) erscheint bei jedem Fund als Kurzname, z. B. „CC BY-SA 4.0“. |
| /F34/ | M | Suche abbrechbar. Fehler einzelner Unterseiten werden gesammelt, die Suche läuft weiter. |

### 4.3 Auswahl und Download

| Nr. | Prio | Anforderung |
|-----|---|-------------|
| /F40/ | M | Fundliste mit Haken, Art, Name, Größe (laut HTML), Lizenz, Adresse und Status. Filter nach Art und Suchtext, „Alle“/„Keine“ für die sichtbaren Zeilen, Zähler „n ausgewählt, m von k angezeigt“. |
| /F41/ | M | Einträge der Fundliste lassen sich entfernen, einzeln oder viele auf einmal, wie in PY_001.01_FileManipulator: markieren per Klick, Strg+Klick, Umschalt+Klick oder Strg+A, Esc hebt die Markierung auf. Der flache Knopf „Markierte entfernen (n)“ mit Papierkorb-Symbol zeigt die Anzahl, Entf wirkt genauso. Eine Rückfrage nennt bis zu zehn Namen. Entfernt wird nur aus der Liste, Dateien und Verlauf bleiben unberührt. Während Suche oder Download gesperrt. |
| /F42/ | M | „Herunterladen“ lädt alle angehakten, sichtbaren Zeilen in den Zielordner, mehrere gleichzeitig (Standard 4). Fortschritt je Zeile und gesamt, abbrechbar. Halbe Dateien bleiben nicht liegen (`.part`). Solange gesucht oder geladen wird, sind alle Eingaben gesperrt und sichtbar ausgegraut: Adresse, Seitenbereich, Filter, „Alle“/„Keine“, die Haken der Liste, „Herunterladen“ und die Navigationsleiste. Bedienbar bleiben „Abbrechen“, „Ordner öffnen“, das Blättern in der Liste und der Doppelklick zum Öffnen. |
| /F43/ | M | Ein neuer Download leert zuerst die ganze Spalte „Status“ samt Farbe. „Status löschen (n)“ (Radiergummi-Symbol) bzw. die Rücktaste leert sie für die markierten Zeilen, ohne Rückfrage. Während Suche oder Download gesperrt. |
| /F44/ | M | Unterordner je Seite einstellbar: keiner, Domain, Domain mit Datum. |
| /F45/ | M | Bilder, Videos (mit Streams) und Audio landen in getrennten Ordnern, je einstellbar (Standard `Bilder`, `Videos`, `Audio`). Ein Name gilt im Zielordner, ein voller Pfad wird so verwendet, leer heißt direkt im Zielordner. Der Unterordner je Seite (/F44/) liegt darunter. |
| /F46/ | M | Vorhandene Datei gleichen Namens: nummerieren (`name-2.jpg`), überspringen oder überschreiben. |
| /F48/ | S | Nach dem Download wird die echte Bildgröße geprüft. Zu kleine Bilder und Dateien unter der Mindestgröße in KB werden verworfen („zu klein“). |
| /F50/ | S | Duplikate: Eine schon geladene Datei-Adresse oder ein schon geladener Inhalt (SHA-256) wird nicht erneut gespeichert („schon geladen“). Bei der Suche stehen bekannte Adressen gleich ohne Haken in der Liste. Abschaltbar. |
| /F51/ | S | Meldet ein Server Überlastung (HTTP 429 oder 503), wartet der Download die genannte Zeit (`Retry-After`), sonst 2, 4, 8 … s (höchstens 60 s), und versucht es erneut, bis zur eingestellten Zahl an Wiederholungen (Standard 4). |
| /F52/ | M | Streams (`.m3u8`, `.mpd`) setzt ffmpeg ohne Neukodierung zu mp4 zusammen. Allgemeine Namen wie `index.m3u8` bekommen die Domain vorangestellt. |
| /F53/ | M | Videos werden immer als mp4 abgelegt. Andere Formate (z. B. webm, mov) packt ffmpeg um (`-c copy`), scheitert das, kodiert es neu (H.264/AAC). Ohne ffmpeg bleibt das Original mit dem Hinweis „nicht in mp4 umgewandelt“. |
| /F54/ | S | yt-dlp-Funde lädt yt-dlp, Dateiname aus Titel und ID. yt-dlp bevorzugt mp4-Quellen und wandelt sonst nach mp4 um. |
| /F56/ | S | Jede geladene Datei wird mit Adresse, Seite, Art, Pfad, Größe und Prüfsumme in der Datenbank vermerkt. Doppelklick öffnet die geladene Datei, sonst die Adresse im Browser. „Ordner öffnen“ zeigt den Zielordner. |

### 4.4 Einstellungen

| Nr. | Prio | Anforderung |
|-----|---|-------------|
| /F70/ | M | Alle Parameter aus Kapitel 5 (/D30/) sind im Screen „Einstellungen“ änderbar, je Feld mit Erklärung und Standardwert. „Standardwerte“ trägt die Standards ins Formular ein, „Speichern“ prüft und schreibt alle Werte. |

---

## 5. Produktdaten

| Nr. | Daten |
|-----|-------|
| /D10/ | SQLite-Datenbank `loadimagesstreams.db` im Datenordner `~/Dataspace/PY_006.01_LoadImagesStreams/`. Tabelle `pages` (benutzte Seiten, `url` UNIQUE) und `downloads` (geladene Dateien, `url` UNIQUE, `sha256` indiziert). Schema in `app/db/schema.sql`, Migrationen über `PRAGMA user_version`. |
| /D20/ | Geladene Dateien im Zielordner, Standard `~/Dataspace/PY_006.01_LoadImagesStreams/Ablage/`, darin `Bilder/`, `Videos/` und `Audio/` (/F45/) und je nach Einstellung ein Unterordner je Domain. |
| /D30/ | `config.ini` im Datenordner, geschrieben vom Screen „Einstellungen“: Ablage (Ordner, Ordner je Art, Unterordner, vorhandene Datei, Duplikate), Suche (Endungslisten, Linktiefe, Max. Seiten, Seiten-Parameter, höchste Seitennummer, yt-dlp, Vorauswahl), Größenfilter (Breite, Höhe, KB), Netz (User-Agent, Zeitlimit, gleichzeitige Downloads, Wiederholungen, robots.txt, Referer), Programme (ffmpeg, yt-dlp), Meldungsdauer. |
| /D40/ | `state.ini` im Datenordner (nicht versioniert): Fenster, Dunkelmodus, Spaltenbreiten, letzte Adresse, Filter, Seitenbereich, Ansicht im Verlauf (Liste oder Vorschaubilder). |

---

## 6. Produktleistungen

| Nr. | Leistung |
|-----|----------|
| /L10/ | Die Oberfläche bleibt während Suche und Download bedienbar (Hintergrund-Threads). |
| /L20/ | Eine HTML-Seite wird höchstens bis 10 MB gelesen. |
| /L30/ | Auch bei mehreren tausend Funden bleibt die Oberfläche während des Downloads bedienbar. Gemessen mit 2000 Dateien vom lokalen Server: längste Pause der Ereignisschleife unter 0,1 s. |

---

## 7. Qualitätsanforderungen

| Merkmal | Anforderung |
|---------|-------------|
| Zuverlässigkeit | Netz- und Serverfehler erscheinen je Datei in der Spalte „Status“ und brechen den Lauf nicht ab. |
| Wartbarkeit | Fachlogik (`urls`, `scanner`, `downloader`, `db`) ohne GUI und mit Tests gegen einen lokalen HTTP-Server. |
| Portabilität | Reine PyPI-Abhängigkeiten (PySide6, qtawesome), Netz über die Standardbibliothek. Lauffähig unter Python ≥ 3.14. |

---

## 8. Benutzungsoberfläche

| Nr. | Anforderung |
|-----|-------------|
| /B10/ | Ein Hauptfenster. Links feste Icon-only-Navigationsleiste (Beschriftung nur als Tooltip), rechts der Screen (`QStackedWidget`). |
| /B20/ | Kein Toolbar/Menü. Look & Feel/Hell-Dunkel-Umschalter sitzt im Screen „Einstellungen". |
| /B25/ | Schließen von Hand (X der Titelleiste, Alt+F4, Fenstermenü) fragt „Soll das Programm wirklich beendet werden?“ mit „Beenden“ (Standard) und „Abbrechen“ (Esc). Erst nach „Beenden“ wird gespeichert und beendet, laufende Downloads werden abgebrochen. Schließt sich das Programm selbst (z. B. Neustart nach einem Wechsel des Datenordners), kommt keine Rückfrage. Wie in allen MWG-Projekten: gemeinsame Datei `app/gui/widgets/quit_confirm.py`. |
| /B26/ | Beim Start erscheint sofort ein Startfenster mit Programmname und dem Hinweis „Daten werden geladen …“. Darunter steht, was gerade geladen wird. Es schließt sich, sobald das Hauptfenster erscheint, frühestens aber nach der Mindestdauer (Standard 5 Sekunden, im Screen „Einstellungen“ unter „Darstellung“, Zeile „Startfenster“ änderbar, 0–60 s, gespeichert in `startup_splash.ini` im Datenordner). Wie in allen MWG-Projekten: gemeinsame Datei `app/gui/widgets/startup_splash.py`. |
| /B30/ | Screens: „Laden“ (Wolke), „Verlauf“ (Uhr), „Einstellungen“ (Zahnrad, letzter Eintrag). Tabellenspalten in der Breite verstellbar, Breiten in `state.ini`, die Spalte „Adresse“ füllt die Restbreite. |
| /B40/ | Statuszeile: Links erscheint zu jeder Tätigkeit eine Meldung (Suche gestartet, aktuelle Seite, Ergebnis, Download gestartet, Fortschritt „n von m fertig“ mit Zwischenstand und zuletzt fertiger Datei, Ende oder Abbruch, Filter, Auswahl, Öffnen von Datei, Ordner oder Adresse, Wechsel des Screens, Aktionen im Verlauf und in den Einstellungen). Rechts steht fest der Zustand „Bereit“, „Suche läuft …“ oder „Download n von m“. |

---

## 9. Nichtfunktionale Anforderungen

| Nr. | Anforderung |
|-----|-------------|
| /NF10/ | Kein Datenversand außer den Abrufen der angegebenen Seiten und Dateien. Keine Telemetrie. |
| /NF20/ | Das Programm meldet sich mit einer einstellbaren Kennung (User-Agent) und beachtet standardmäßig robots.txt. |

---

## 10. Technische Produktumgebung

### 10.1 Software
- Python ≥ 3.14.
- **PySide6** (Qt für Python) – GUI, Bildgröße (`QImageReader`).
- **qtawesome** – Symbole (Material Design Icons, `mdi6`).
- Standardbibliothek: `urllib`, `html.parser`, `sqlite3`, `hashlib`.
- Optional **ffmpeg** (Streams) und **yt-dlp** (eingebettete Videos) als externe Programme.
- Entwicklungswerkzeuge: `ruff`, `pyright`, `pytest`.

### 10.2 Hardware
Handelsüblicher Desktop-/Notebook-Rechner mit grafischer Oberfläche und Internetzugang.

### 10.3 Orgware
- Ausführung in einer virtuellen Umgebung (`.venv`).
- Start unter Windows über `start.cmd` bzw. `.venv\Scripts\python main.py`, unter
  Linux über `./start.sh` bzw. `.venv/bin/python main.py`.
- Rollout als PyInstaller-Programmdatei über `PY_000.11_RollOut/build_rollout.py LoadImagesStreams`.

### 10.4 Produkt-Schnittstellen
HTTP/HTTPS, Dateisystem (Zielordner, Datenordner), externe Programme ffmpeg und yt-dlp,
Standardbrowser und Dateimanager über `QDesktopServices`.

---

## 11. Spezielle Anforderungen an die Entwicklungs- und Produktumgebung

| Nr. | Anforderung |
|-----|-------------|
| /E10/ | Quellcode, Kommentare, Commit-Nachrichten und Dokumentation auf Deutsch. |
| /E20/ | `ruff check` und `pyright` müssen fehlerfrei durchlaufen. |
| /E30/ | Tests laufen nie gegen die echte Datenbank oder den echten Datenordner (`MWG_DATASPACE` in `tests/conftest.py`), Netz-Tests nur gegen einen lokalen HTTP-Server. |
| /E40/ | Bekannte Fehler und deren Behebung werden in [Errors.md](Errors.md) nachgeführt. |

---

## 12. Gliederung in Komponenten

| Komponente | Inhalt |
|------------|--------|
| `main.py` | Einstiegspunkt, Argumente, Logging, Startfenster. |
| `app/config.py` | alle Parameter (`PARAMS`) in `config.ini`, Prüfung und Speichern. |
| `app/urls.py` | Adressen normalisieren, Seitenbereich, Dateinamen. |
| `app/scanner.py` | Seite(n) abrufen und nach Medien durchsuchen, yt-dlp-Abfrage. |
| `app/downloader.py` | Download direkt, per ffmpeg oder yt-dlp, Größen- und Duplikatprüfung. |
| `app/jobs.py` | Suche und Download in Hintergrund-Threads mit Qt-Signalen. |
| `app/db/` | `database.py` (Verbindung, Migrationen), `repository.py` (alles SQL), `schema.sql`. |
| `app/gui/main_window.py` | Hauptfenster: Navigationsleiste, Screen-Stack, Statuszeile, Theme-Umschaltung. |
| `app/gui/screens/` | `load_screen.py`, `history_screen.py`, `settings_screen.py`. |
| `app/gui/widgets/` | gemeinsame Bausteine der MWG-Projekte, `thumbnails.py` (Vorschaubilder). |
| `app/gui/themes/` | `base_theme.py`, `controls_theme.py`, `load_theme.py`. |
| `app/settings.py`, `app/debug.py`, `app/dataspace.py` | `state.ini`, Debug-Logging, Datenordner. |

---

## 13. Ergänzungen

- Vorbild für Aufbau und Einstellungen: PY_005.01_VideoMonitoring (`PARAMS` in `config.py`).
- Rollout-Eintrag in `PY_000.11_RollOut/build_rollout.sh`.

### Änderungsprotokoll

| Version | Datum | Änderung |
|---------|-------|----------|
| 1.0 | 2026-12-01 | Erste Fassung, vollständig umgesetzt. |
| 1.1 | 2026-12-01 | Nach dem ersten Test: Eingaben während Suche und Download gesperrt (/F42/), Statuszeile mit Meldung zu jeder Tätigkeit und fester Zustandsanzeige (/B40/). |
| 1.2 | 2026-12-01 | Nach dem zweiten Test: Einfrieren beim Download behoben (Errors.md Nr. 1), Wiederholung bei HTTP 429/503 (/F51/, Errors.md Nr. 2), Einträge der Fundliste entfernbar, einzeln und in Masse wie in PY_001.01 (/F41/). |
| 1.3 | 2026-12-01 | Nach dem dritten Test: Status beim neuen Download und für markierte Zeilen löschbar (/F43/), Verlauf mit Umbenennen, Löschen und Vorschaubildern (/F15/, /F17/), Meldung erreichter Höchstwerte (/F25/), Videos immer als mp4 (/F52/–/F54/), getrennte Ordner für Bilder, Videos und Audio (/F45/). |
| 1.4 | 2026-12-10 | Lauffähig unter Windows 11 (ohne WSL2) und Linux aus demselben Quellbaum. Neu sind die gemeinsame Datei `app/oscompat.py` (unter Windows Unterprozesse ohne Konsolenfenster und mit UTF-8-Ausgabe, Befehlszeilen nach Windows-Regeln), das Startskript `start.cmd` und die VS-Code-Konfiguration für beide Systeme. Die Zeigerdatei des Datenordners liegt unter Windows in `%APPDATA%\MWG\dataspace.ini`. Dateinamen, die einem reservierten Windows-Gerätenamen entsprechen (`CON`, `NUL`, `COM1` …), bekommen ein „_“ vorangestellt. yt-dlp gibt seine Meldungen als UTF-8 aus. Mindestversion ist Python 3.14 (`requires-python`), weil der Code `except A, B:` ohne Klammern verwendet. Der Projektordner beginnt jetzt mit dem dreistelligen Sprachkürzel `PY_` (vorher `P`), ebenso Datenordner, `PROJECT_NAME` und GitHub-Repo. |
| 1.5 | 2026-12-20 | Nur eine Instanz je App (app/single_instance.py): ein zweiter Start holt das Fenster der laufenden Instanz nach vorn und beendet sich. Technik: lokaler Server (QLocalServer) je App und Datenordner; `MWG_ALLOW_MULTIPLE=1` schaltet die Sperre ab. |

---

## 14. Glossar

| Begriff | Bedeutung |
|---------|-----------|
| DASH | Streaming-Verfahren mit Wiedergabeliste `.mpd`. |
| Datenordner | `~/Dataspace/PY_006.01_LoadImagesStreams/` mit `config.ini`, `state.ini`, Datenbank und Standard-Ablage. |
| HLS | Streaming-Verfahren mit Wiedergabeliste `.m3u8` und vielen kleinen Teilstücken. |
| Linktiefe | Wie viele Link-Ebenen ab der Startseite mit durchsucht werden. |
| Referer | HTTP-Kopfzeile mit der Seite, von der ein Abruf ausgeht. Manche Server liefern Bilder nur damit aus. |
| robots.txt | Datei eines Webservers, die festlegt, welche Seiten Programme abrufen dürfen. |
| Seitenbereich | Die Seiten 1 bis n einer Galerie, erzeugt über den Parameter `page=` oder `{page}` in der Adresse. |
| SHA-256 | Prüfsumme über den Dateiinhalt. Gleiche Prüfsumme heißt gleicher Inhalt. |
| yt-dlp | Externes Programm, das Videos aus vielen Webseiten herunterlädt. |
