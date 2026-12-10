# LoadImagesStreams – Erster Entwurf (Architektur & GUI)

Grundlage: [Pflichtenheft.md](Pflichtenheft.md). Dieser Entwurf hält die
grundlegenden Architekturentscheidungen fest, auf denen die Implementierung
aufbaut.

Technischer Rahmen: PySide6, qtawesome, Python ≥ 3.14.

---

## 1. Technologiewahl

PySide6 wie in allen MWG-Projekten. Für Netz und HTML genügt die Standardbibliothek
(`urllib.request`, `html.parser`). So kommt keine weitere Abhängigkeit ins Rollout, und
`requests` oder BeautifulSoup brächten für die einfachen Abrufe keinen Vorteil.
JavaScript wird nicht ausgeführt. Für Seiten, die Videos per Skript nachladen, fragt das
Programm yt-dlp, das dafür eigene Extraktoren mitbringt. Streams (HLS/DASH) setzt ffmpeg
ohne Neukodierung zusammen. Beide sind externe Programme mit einstellbarem Pfad.

## 2. Architektur

Fachlogik ohne GUI in `app/urls.py`, `app/scanner.py`, `app/downloader.py` und `app/db/`.
`app/jobs.py` verbindet sie mit der GUI. `ScanJob` und `DownloadJob` sind `QObject`s im
GUI-Thread, die ihre Arbeit in Python-Threads erledigen und Ergebnisse per Signal melden.
Qt stellt diese Signale in die Ereignisschleife des GUI-Threads zu, deshalb schreibt nur
der GUI-Thread in die Datenbank.

Der Download arbeitet mit einem `ThreadPoolExecutor` (Einstellung „Gleichzeitig“). Vor dem
Start liest der Screen die bekannten Adressen und Prüfsummen aus der Datenbank in ein
`Known`-Objekt. Während des Laufs wächst es unter einer Sperre mit, damit zwei Adressen mit
gleichem Inhalt auch im selben Lauf nur einmal gespeichert werden. Zielnamen werden
ebenfalls unter einer Sperre reserviert, damit parallele Downloads nicht denselben Namen
belegen.

Ablauf eines direkten Downloads:

1. Abruf mit User-Agent und (abschaltbar) Referer.
2. Dateiname aus `Content-Disposition` bzw. der Adresse, fehlende Endung aus dem
   Content-Type.
3. Schreiben in eine versteckte `.part`-Datei, dabei SHA-256 berechnen.
4. Mindestgröße (KB) und Bildgröße (`QImageReader`, liest nur den Dateikopf) prüfen.
5. Zielpfad nach der Einstellung „Vorhandene Datei“ bestimmen, Prüfsumme gegen `Known`.
   Der Ordner hängt von der Art ab (`kind_folder`: Bilder, Videos samt Streams, Audio),
   darunter liegt der Unterordner je Seite.
6. Umbenennen. Ein Video in anderem Format als mp4 packt ffmpeg dabei um (`-c copy`), nur
   wenn das scheitert, kodiert es neu. Der Name wird vorher mit `.mp4` reserviert, die
   Prüfsumme bleibt die des Originals, damit die Duplikaterkennung beim nächsten Lauf greift.
   Die `.part`-Datei wird in jedem Fall entfernt.

Ist eine Grenze aus den Einstellungen erreicht, sagt das Programm es: `ScanResult.limits`
sammelt die Meldungen der Suche (Max. Seiten), `RetriesExhausted` erklärt aufgebrauchte
Wiederholungen, und der Screen „Laden“ setzt eine zu große Seitennummer auf den Höchstwert
zurück. Die Seitenfelder selbst lassen deshalb mehr zu als die Einstellung, sonst würde
QSpinBox eine zu große Eingabe stillschweigend verwerfen.

## 3. Datenbank

SQLite über `sqlite3`, `Repository` kapselt alles SQL, Migrationen über `PRAGMA
user_version` (Schema in `app/db/schema.sql`).

| Tabelle | Inhalt |
|---------|--------|
| `pages` | benutzte Seiten. `url` UNIQUE, Titel, erste und letzte Suche, Anzahl Suchen, Funde der letzten Suche. |
| `downloads` | geladene Dateien. `url` UNIQUE, `page_id` (bei gelöschter Seite NULL), Art, Pfad, Größe, `sha256`, Zeitpunkt. |

Duplikate verhindert die Datenbank selbst. `INSERT … ON CONFLICT(url) DO UPDATE`
aktualisiert einen vorhandenen Eintrag, statt einen zweiten anzulegen. Damit das greift,
normalisiert `urls.normalize` jede Adresse vorher. Löscht der Anwender eine Seite aus dem
Verlauf, bleiben ihre Downloads erhalten und werden weiter als Duplikat erkannt.

## 4. GUI

| Screen | Inhalt |
|--------|--------|
| Laden | Adresszeile (editierbare Liste der benutzten Adressen), Seitenbereich, Art-Filter und Suchfeld, Fundliste mit Haken, Zielordner, Fortschritt, „Abbrechen“, „Herunterladen“. |
| Verlauf | Seiten aus der Datenbank, darunter (Splitter) die Dateien der markierten Seite als Tabelle oder Vorschaubilder (`QStackedWidget`), „Umbenennen …“, „Löschen (n) …“. |
| Einstellungen | gemeinsamer Aufbau (`settings_form.py`), alle `PARAMS`, Datenordner, gespeicherte Eingaben. |

Der Seitenbereich steht im Screen „Laden“ und nicht in den Einstellungen, weil er sich von
Galerie zu Galerie ändert. Nur der Name des Parameters und die Höchstnummer sind
Einstellungen. Die gewählten Werte merkt sich `state.ini`.

Solange `LoadScreen.busy` gilt (Suche oder Download), sperrt `_update_buttons` alle
Eingaben des Screens und `MainWindow.set_busy` die Navigationsleiste. Die Haken der Liste
verlieren dabei `ItemIsEnabled`/`ItemIsUserCheckable`, die Zeilen bleiben markier- und
blätterbar. `load_theme.py` gibt gesperrten Eingabefeldern und flachen Knöpfen ein
sichtbares Grau, das `base_theme.py` nur für normale Knöpfe vorsieht. Meldungen zu jeder
Tätigkeit gehen über `snackbar`/`set_status` links in die Statusleiste, der feste Zustand
rechts steht in `MainWindow.activity`.

Die Fundliste hat Mehrfachauswahl wie die Ergebnislisten in PY_001.01_FileManipulator
(Klick, Strg/Umschalt, Strg+A, Esc, Entf und „Markierte entfernen (n)“ mit Rückfrage).
`itemChanged` wertet nur die Haken-Spalte aus. Fortschritt kommt je Datei höchstens alle
0,25 s (Errors.md Nr. 1).

„Status löschen (n)“ und ein neuer Download setzen Text und Farbe der Statuszellen zurück.
`_set_status` entfernt dazu die Vordergrundfarbe, wenn keine angegeben ist, sonst bliebe ein
früheres Rot stehen.

Die Vorschaubilder im Verlauf erzeugt `ThumbnailLoader` (`app/gui/widgets/thumbnails.py`)
in zwei Threads: `QImageReader` mit `setScaledSize` für Bilder, ein Standbild per ffmpeg
für Videos. Das fertige `QImage` kommt per Signal in den GUI-Thread und bleibt für die
Laufzeit im Speicher. Angefordert wird erst, wenn die Vorschau sichtbar ist. Jedes Bild
wird mittig auf ein Quadrat gesetzt, damit alle Namen auf einer Höhe stehen.

Durchsichtige Container innerhalb eines Panels heißen `plainBox` (`load_theme.py`), sonst
bekämen sie samt Beschriftungen die Fensterfarbe.

## 5. Projektstruktur

Siehe Pflichtenheft, Kapitel 12 (Gliederung in Komponenten).

## 6. Offene Punkte

- Vorschau eines Bildes in der Fundliste (/Z200/). Im Verlauf gibt es sie schon (/F15/).
- Seitenzahl einer Galerie automatisch erkennen (/Z210/).
- Der yt-dlp-Weg ist nur von Hand gegen echte Seiten zu prüfen. Die automatischen Tests
  decken direkte Downloads und ffmpeg-Streams gegen einen lokalen Server ab.
