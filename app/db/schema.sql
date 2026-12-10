-- LoadImagesStreams-Datenbankschema v1 (Pflichtenheft Kapitel 5, Entwurf Kapitel 3).
-- Zeitstempel als ISO-8601-Text in UTC. Doppelte Einträge verhindern die
-- UNIQUE-Schlüssel, nicht die Programmlogik.

-- Benutzte Seiten-URLs (/F10/, /D10/): jede URL genau einmal, eine erneute
-- Suche zählt nur hoch.
CREATE TABLE pages (
    id          INTEGER PRIMARY KEY,
    url         TEXT NOT NULL UNIQUE,      -- normalisiert (siehe app/urls.py)
    title       TEXT NOT NULL DEFAULT '',  -- <title> der Seite beim letzten Abruf
    first_used  TEXT NOT NULL,
    last_used   TEXT NOT NULL,
    searches    INTEGER NOT NULL DEFAULT 1,
    found       INTEGER NOT NULL DEFAULT 0 -- Treffer der letzten Suche
);

-- Heruntergeladene Dateien (/F60/): jede Datei-URL genau einmal; über sha256
-- wird derselbe Inhalt unter anderer Adresse erkannt.
CREATE TABLE downloads (
    id         INTEGER PRIMARY KEY,
    url        TEXT NOT NULL UNIQUE,
    page_id    INTEGER REFERENCES pages(id) ON DELETE SET NULL,
    kind       TEXT NOT NULL,              -- Bild, Video, Audio, Stream
    file_path  TEXT NOT NULL,              -- Speicherort beim Herunterladen
    size       INTEGER NOT NULL DEFAULT 0, -- Byte
    sha256     TEXT NOT NULL DEFAULT '',   -- leer bei Streams (ffmpeg/yt-dlp)
    loaded_at  TEXT NOT NULL
);
CREATE INDEX idx_downloads_sha256 ON downloads(sha256) WHERE sha256 <> '';
CREATE INDEX idx_downloads_page ON downloads(page_id);
