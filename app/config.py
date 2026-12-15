"""Einstellbare Parameter in config.ini (im Datenordner ``~/Dataspace/<Projektname>/``,
siehe app/dataspace.py).

Alle Werte sind im Screen „Einstellungen“ änderbar; „Speichern“ schreibt die
ganze Datei neu (``save``) – samt Erklärung je Wert als Kommentar, damit sie
auch von Hand lesbar bleibt. Fehlt die Datei, ein Abschnitt oder ein Wert (oder
ist er ungültig), greift stillschweigend der eingebaute Standard aus ``PARAMS``.

``current()`` liefert die gerade gültigen Werte als unveränderliches ``Config``;
eine laufende Suche bzw. ein laufender Download arbeitet mit dem Stand seines
Starts weiter.

Im Unterschied zu :mod:`app.settings` (zuletzt verwendete Eingaben, Fenster in
``state.ini``) stehen hier nur die Parameter, die der Nutzer bewusst einstellt.
"""

from __future__ import annotations

import configparser
import logging
from dataclasses import dataclass
from pathlib import Path

from app.dataspace import DATA_DIR

CONFIG_FILE = DATA_DIR / "config.ini"
DB_PATH = DATA_DIR / "loadimagesstreams.db"
_log = logging.getLogger("loadimagesstreams")

# Unterordner im Zielordner je Seite.
SUBFOLDERS = ("keiner", "domain", "domain_datum")
# Umgang mit einer schon vorhandenen Datei gleichen Namens.
EXISTING = ("nummerieren", "ueberspringen", "ueberschreiben")
# Videos und Streams werden immer in diesem Format abgelegt (/F53/).
VIDEO_FORMAT = "mp4"
# Einstellungen der Ordner je Art (/F45/); Streams gehören zu den Videos.
KIND_FOLDER_KEYS = {"Bild": "bilder_ordner", "Video": "videos_ordner",
                    "Stream": "videos_ordner", "Audio": "audio_ordner"}  # fmt: skip


def _home_relative(path: Path) -> str:
    """Pfad mit „~“ statt des Benutzerordners (lesbarer Standardwert)."""
    try:
        return "~/" + path.relative_to(Path.home()).as_posix()
    except ValueError:
        return str(path)


@dataclass(frozen=True)
class Param:
    """Ein Parameter in config.ini: Standard, Typ, Grenzen und Erklärung."""

    default: str
    kind: str  # "int", "bool", "str", "choice" oder "exts" (Liste von Dateiendungen)
    help: str
    lo: int | None = None
    hi: int | None = None
    choices: tuple[str, ...] = ()
    optional: bool = False  # "str": leer ist erlaubt (sonst gilt leer als ungültig)


# Reihenfolge = Reihenfolge in config.ini. Schlüssel: (Abschnitt, Name).
PARAMS: dict[tuple[str, str], Param] = {
    ("ablage", "ordner"): Param(
        _home_relative(DATA_DIR / "Ablage"),
        "str",
        "Zielordner für die heruntergeladenen Dateien (Standard im Datenordner).",
    ),
    ("ablage", "unterordner"): Param(
        "domain",
        "choice",
        "Unterordner je Seite: „keiner“, „domain“ (z. B. commons.wikimedia.org) oder "
        "„domain_datum“ (Domain mit Tagesdatum).",
        choices=SUBFOLDERS,
    ),
    ("ablage", "bilder_ordner"): Param(
        "Bilder",
        "str",
        "Ordner für Bilder. Ein Name gilt innerhalb des Zielordners, ein voller Pfad "
        "(C:\\… oder ~\\…) wird so verwendet. Leer: direkt in den Zielordner.",
        optional=True,
    ),
    ("ablage", "videos_ordner"): Param(
        "Videos",
        "str",
        "Ordner für Videos und Streams (immer als mp4), wie beim Ordner für Bilder.",
        optional=True,
    ),
    ("ablage", "audio_ordner"): Param(
        "Audio", "str", "Ordner für Audiodateien, wie beim Ordner für Bilder.", optional=True
    ),
    ("ablage", "vorhanden"): Param(
        "nummerieren",
        "choice",
        "Liegt schon eine Datei gleichen Namens im Ordner: „nummerieren“ (name-2.jpg), "
        "„ueberspringen“ oder „ueberschreiben“.",
        choices=EXISTING,
    ),
    ("ablage", "doppelte_ausschliessen"): Param(
        "true",
        "bool",
        "Schon einmal geladene Dateien (gleiche Adresse oder gleicher Inhalt laut "
        "Datenbank) nicht noch einmal speichern.",
    ),
    ("suche", "bild_endungen"): Param(
        "jpg, jpeg, png, gif, webp, avif, svg, bmp, tif, tiff",
        "exts",
        "Dateiendungen, die als Bild gelten.",
    ),
    ("suche", "video_endungen"): Param(
        "mp4, webm, mkv, mov, m4v, ogv, avi", "exts", "Dateiendungen, die als Video gelten."
    ),
    ("suche", "audio_endungen"): Param(
        "mp3, ogg, oga, opus, m4a, aac, flac, wav",
        "exts",
        "Dateiendungen, die als Audio gelten.",
    ),
    ("suche", "stream_endungen"): Param(
        "m3u8, mpd",
        "exts",
        "Dateiendungen von Streams (HLS-/DASH-Wiedergabelisten), die ffmpeg zu einer "
        "Videodatei zusammensetzt.",
    ),
    ("suche", "tiefe"): Param(
        "0",
        "int",
        "Verlinkte Seiten derselben Domain mit durchsuchen: 0 = nur die angegebene Seite, "
        "1 = auch die direkt verlinkten Seiten usw.",
        0,
        3,
    ),
    ("suche", "max_seiten"): Param(
        "30",
        "int",
        "Höchstens so viele Seiten je Suche abrufen (ein gewählter Seitenbereich wird "
        "immer ganz abgerufen).",
        1,
        500,
    ),
    ("suche", "seiten_parameter"): Param(
        "page",
        "str",
        "Name des Abfrage-Parameters für die Seitennummer (…?page=3), wenn im Screen "
        "„Laden“ ein Seitenbereich gewählt ist. Steht „{page}“ in der Adresse, wird "
        "stattdessen das ersetzt.",
    ),
    ("suche", "max_seitennummer"): Param(
        "100", "int", "Höchste wählbare Seitennummer im Screen „Laden“.", 1, 100000
    ),
    ("suche", "ytdlp"): Param(
        "true",
        "bool",
        "Die Seite zusätzlich mit yt-dlp nach eingebetteten Videos und Streams fragen "
        "(findet Videos, die erst per Skript in die Seite kommen).",
    ),
    ("suche", "vorauswahl"): Param(
        "true", "bool", "Gefundene Dateien gleich zum Herunterladen ankreuzen."
    ),
    ("filter", "min_breite"): Param(
        "100",
        "int",
        "Kleinere Bilder (Symbole, Zähl-Pixel) werden ausgelassen, Breite in Bildpunkten "
        "(0 = alle).",
        0,
        10000,
    ),
    ("filter", "min_hoehe"): Param(
        "100", "int", "Wie Mindestbreite, für die Höhe (0 = alle).", 0, 10000
    ),
    ("filter", "min_kb"): Param(
        "0", "int", "Kleinere Dateien werden nicht gespeichert, in KB (0 = alle).", 0, 1_000_000
    ),
    ("netz", "user_agent"): Param(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LoadImagesStreams/1.0",
        "str",
        "Kennung, mit der sich das Programm bei den Servern meldet.",
    ),
    ("netz", "timeout_s"): Param(
        "30", "int", "Wartezeit auf eine Antwort des Servers in Sekunden.", 3, 600
    ),
    ("netz", "parallel"): Param("4", "int", "So viele Dateien gleichzeitig herunterladen.", 1, 16),
    ("netz", "wiederholungen"): Param(
        "4",
        "int",
        "Meldet ein Server Überlastung (HTTP 429/503), so oft nach einer Pause erneut "
        "versuchen (Pause laut Server, sonst 2, 4, 8 … s, höchstens 60 s).",
        0,
        10,
    ),
    ("netz", "robots"): Param(
        "true",
        "bool",
        "robots.txt der Seite beachten: Verbotene Seiten werden nicht durchsucht.",
    ),
    ("netz", "referer"): Param(
        "true",
        "bool",
        "Die durchsuchte Seite als Referer mitsenden (manche Server liefern Bilder sonst "
        "nicht aus).",
    ),
    ("programm", "ffmpeg"): Param("ffmpeg", "str", "Programmname oder voller Pfad zu ffmpeg."),
    ("programm", "ytdlp"): Param("yt-dlp", "str", "Programmname oder voller Pfad zu yt-dlp."),
    ("ui", "snackbar_timeout_ms"): Param(
        "3000", "int", "Anzeigedauer kurzer Meldungen in der Statuszeile (ms).", 500, 60000
    ),
}

_TRUE = ("true", "ja", "1", "on", "yes")
_FALSE = ("false", "nein", "0", "off", "no")


@dataclass(frozen=True)
class Config:
    """Alle Parameter mit ihren gerade gültigen, geprüften Werten."""

    target_dir: Path
    subfolder: str
    kind_dirs: dict[str, str]  # Art -> Ordner laut Einstellung (Name oder Pfad, leer = keiner)
    existing: str
    skip_duplicates: bool
    image_exts: frozenset[str]
    video_exts: frozenset[str]
    audio_exts: frozenset[str]
    stream_exts: frozenset[str]
    depth: int
    max_pages: int
    page_param: str
    max_page_number: int
    use_ytdlp: bool
    preselect: bool
    min_width: int
    min_height: int
    min_kb: int
    user_agent: str
    timeout_s: int
    parallel: int
    retries: int
    robots: bool
    referer: bool
    ffmpeg: str
    ytdlp: str
    snackbar_timeout_ms: int


def parse_exts(text: str) -> list[str] | None:
    """Liste von Endungen aus „jpg, .png png“ (Komma/Leerzeichen getrennt, Punkt
    erlaubt, ohne Doppelte); ``None`` bei ungültigen Zeichen."""
    result: list[str] = []
    for part in text.replace(",", " ").split():
        ext = part.lstrip(".").lower()
        if not ext.isalnum():
            return None
        if ext not in result:
            result.append(ext)
    return result


def _read_parser() -> configparser.ConfigParser:
    """Liest config.ini; fehlt sie oder ist sie kaputt, bleibt der Parser leer."""
    parser = configparser.ConfigParser(interpolation=None)
    if CONFIG_FILE.exists():
        try:
            parser.read(CONFIG_FILE, encoding="utf-8")
        except (OSError, configparser.Error) as exc:
            _log.warning("config.ini nicht lesbar (%s), verwende Standardwerte", exc)
    return parser


def validate(section: str, key: str, raw: str) -> str | None:
    """Prüft einen Rohwert gegen ``PARAMS`` und liefert ihn normalisiert zurück –
    ``None``, wenn er ungültig ist (falscher Typ, außerhalb der Grenzen)."""
    param = PARAMS[(section, key)]
    text = raw.strip()
    if param.kind == "bool":
        if text.lower() in _TRUE:
            return "true"
        if text.lower() in _FALSE:
            return "false"
        return None
    if param.kind == "int":
        try:
            number = int(text)
        except ValueError:
            return None
        if (param.lo is not None and number < param.lo) or (
            param.hi is not None and number > param.hi
        ):
            return None
        return str(number)
    if param.kind == "choice":
        return text if text in param.choices else None
    if param.kind == "exts":
        exts = parse_exts(text)
        return ", ".join(exts) if exts is not None else None
    # "str": leer gilt als ungültig (dann greift der Standard), außer bei optional
    return text if text or param.optional else None


def raw_values() -> dict[tuple[str, str], str]:
    """Alle Werte so, wie sie gelten (gültiger Wert aus config.ini, sonst Standard) –
    für die Anzeige im Screen „Einstellungen“."""
    parser = _read_parser()
    values: dict[tuple[str, str], str] = {}
    for (section, key), param in PARAMS.items():
        raw = parser.get(section, key, fallback=None)
        checked = None if raw is None else validate(section, key, raw)
        if raw is not None and checked is None:
            _log.warning(
                "config.ini: ungültiger Wert %s.%s = %r, verwende Standard", section, key, raw
            )
        values[(section, key)] = checked if checked is not None else param.default
    return values


def build_config(values: dict[tuple[str, str], str]) -> Config:
    """Wandelt geprüfte Rohwerte (siehe ``raw_values``) in ein typisiertes ``Config``."""

    def text(section: str, key: str) -> str:
        """Rohwert als Text."""
        return values[(section, key)]

    def number(section: str, key: str) -> int:
        """Rohwert als Ganzzahl."""
        return int(values[(section, key)])

    def flag(section: str, key: str) -> bool:
        """Rohwert als Wahrheitswert."""
        return values[(section, key)] == "true"

    def exts(section: str, key: str) -> frozenset[str]:
        """Rohwert als Menge von Endungen."""
        return frozenset(parse_exts(values[(section, key)]) or ())

    return Config(
        target_dir=Path(text("ablage", "ordner")).expanduser(),
        subfolder=text("ablage", "unterordner"),
        kind_dirs={kind: text("ablage", key) for kind, key in KIND_FOLDER_KEYS.items()},
        existing=text("ablage", "vorhanden"),
        skip_duplicates=flag("ablage", "doppelte_ausschliessen"),
        image_exts=exts("suche", "bild_endungen"),
        video_exts=exts("suche", "video_endungen"),
        audio_exts=exts("suche", "audio_endungen"),
        stream_exts=exts("suche", "stream_endungen"),
        depth=number("suche", "tiefe"),
        max_pages=number("suche", "max_seiten"),
        page_param=text("suche", "seiten_parameter"),
        max_page_number=number("suche", "max_seitennummer"),
        use_ytdlp=flag("suche", "ytdlp"),
        preselect=flag("suche", "vorauswahl"),
        min_width=number("filter", "min_breite"),
        min_height=number("filter", "min_hoehe"),
        min_kb=number("filter", "min_kb"),
        user_agent=text("netz", "user_agent"),
        timeout_s=number("netz", "timeout_s"),
        parallel=number("netz", "parallel"),
        retries=number("netz", "wiederholungen"),
        robots=flag("netz", "robots"),
        referer=flag("netz", "referer"),
        ffmpeg=text("programm", "ffmpeg"),
        ytdlp=text("programm", "ytdlp"),
        snackbar_timeout_ms=number("ui", "snackbar_timeout_ms"),
    )


def current() -> Config:
    """Die gerade gültigen Werte (config.ini bei jedem Aufruf neu gelesen)."""
    return build_config(raw_values())


def defaults() -> Config:
    """Die eingebauten Standardwerte (für Tests und als Rückfall)."""
    return build_config({key: param.default for key, param in PARAMS.items()})


def save(values: dict[tuple[str, str], str]) -> None:
    """Schreibt alle Werte nach config.ini (vorher mit ``validate`` prüfen). Die Datei
    wird komplett neu erzeugt, je Wert mit seiner Erklärung als Kommentar, und atomar
    über eine Temp-Datei ersetzt."""
    lines = [
        "# LoadImagesStreams – Einstellungen",
        "#",
        "# Wird vom Screen „Einstellungen“ geschrieben. Änderungen von Hand sind möglich",
        "# und gelten ab der nächsten Suche. Fehlt ein Wert oder ist er ungültig, gilt",
        "# der eingebaute Standard.",
    ]
    section_now = ""
    for (section, key), param in PARAMS.items():
        if section != section_now:
            lines += ["", f"[{section}]"]
            section_now = section
        lines.append(f"# {param.help} (Standard: {param.default})")
        lines.append(f"{key} = {values.get((section, key), param.default)}".rstrip())
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_name(CONFIG_FILE.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(CONFIG_FILE)


# Wird beim Aufbau des Hauptfensters gelesen (Dauer der Snackbar-Meldungen).
SNACKBAR_TIMEOUT_MS: int = current().snackbar_timeout_ms
