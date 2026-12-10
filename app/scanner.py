"""Durchsucht eine Seite bzw. einen Seitenbereich (…?page=1 bis n) und auf Wunsch
verlinkte Seiten derselben Domain nach
Bildern, Videos, Audiodateien und Streams (/F20/–/F34/). Ohne Qt.

Gefunden wird, was frei abrufbar in der Seite steht:

* ``<img>`` (``src``, ``srcset`` – größte Variante, Lazy-Loading-Attribute wie
  ``data-src``), ``<picture><source srcset>``, ``<video>``/``<audio>`` samt
  ``<source>`` und ``poster``;
* Links (``<a href>``) auf Dateien mit bekannter Endung;
* Open-Graph-/Twitter-Angaben (``og:image``, ``og:video`` …);
* absolute Adressen von Videos, Audiodateien und Streams im Skript-/JSON-Text;
* auf Wunsch die Antwort von yt-dlp für Videos, die erst per Skript in die Seite kommen.

Eine Lizenzangabe der Seite (``rel="license"`` oder Link auf creativecommons.org)
wird allen Funden dieser Seite als Hinweis mitgegeben (/F32/).
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import urllib.request
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from urllib.parse import urlsplit

from app import urls
from app.config import Config
from app.debug import get_logger

_log = get_logger("scanner")

KINDS = ("Bild", "Video", "Audio", "Stream")
VIA_DIRECT, VIA_FFMPEG, VIA_YTDLP = "direkt", "ffmpeg", "yt-dlp"
_MAX_PAGE_BYTES = 10 * 1024 * 1024
_LAZY_ATTRS = ("data-src", "data-original", "data-lazy-src", "data-url", "data-full")
_META_KINDS = {
    "og:image": "Bild",
    "og:image:url": "Bild",
    "og:image:secure_url": "Bild",
    "twitter:image": "Bild",
    "twitter:image:src": "Bild",
    "og:video": "Video",
    "og:video:url": "Video",
    "og:video:secure_url": "Video",
    "twitter:player:stream": "Video",
    "og:audio": "Audio",
    "og:audio:url": "Audio",
}
_STREAM_TYPES = ("mpegurl", "dash+xml")


@dataclass(frozen=True)
class Found:
    """Eine gefundene Datei."""

    url: str
    kind: str  # siehe KINDS
    page: str  # Seite, auf der sie gefunden wurde
    name: str = ""  # vorgeschlagener Dateiname (yt-dlp: Titel)
    text: str = ""  # alt-/title-Text
    width: int | None = None  # laut HTML-Attribut
    height: int | None = None
    license: str = ""
    via: str = VIA_DIRECT

    @property
    def size_text(self) -> str:
        """„B×H“, soweit aus dem HTML bekannt."""
        if self.width and self.height:
            return f"{self.width}×{self.height}"
        return ""


@dataclass
class ScanResult:
    """Ergebnis einer Suche."""

    start_url: str
    title: str = ""
    items: list[Found] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)  # abgerufene Seiten
    skipped_small: int = 0  # wegen Größe laut HTML ausgelassen
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False
    limits: list[str] = field(default_factory=list)  # erreichte Höchstwerte (/F25/)


class ScanError(Exception):
    """Die Startseite ließ sich nicht abrufen."""


# ---------------------------------------------------------------- Einordnung
def classify(url: str, cfg: Config, hint: str = "") -> str:
    """Art einer Adresse nach ihrer Endung, sonst ``hint`` (aus dem HTML-Element);
    leer, wenn sie keine gesuchte Datei ist."""
    ext = urls.extension(url)
    if ext in cfg.stream_exts:
        return "Stream"
    if ext in cfg.image_exts:
        return "Bild"
    if ext in cfg.video_exts:
        return "Video"
    if ext in cfg.audio_exts:
        return "Audio"
    if ext in ("html", "htm", "php", "asp", "aspx", "js", "css", "json", "xml", "txt"):
        return ""
    return hint


def license_from_url(href: str) -> str:
    """Kurzname einer Creative-Commons-Lizenz aus ihrer Adresse („CC BY-SA 4.0“, „CC0
    1.0“, „Public Domain“), sonst die Adresse selbst."""
    path = urlsplit(href).path.lower().strip("/").split("/")
    if "creativecommons.org" in href.lower():
        if len(path) >= 2 and path[0] == "licenses":
            version = path[2] if len(path) > 2 else ""
            return f"CC {path[1].upper()} {version}".strip()
        if len(path) >= 2 and path[0] == "publicdomain":
            if path[1] == "zero":
                return f"CC0 {path[2] if len(path) > 2 else ''}".strip()
            return "Public Domain"
    return href


def _largest_from_srcset(srcset: str) -> str:
    """Adresse der größten Variante aus ``srcset`` („a.jpg 480w, b.jpg 1080w“)."""
    best, best_size = "", -1.0
    for candidate in srcset.split(","):
        parts = candidate.strip().split()
        if not parts:
            continue
        size = 1.0
        if len(parts) > 1:
            try:
                size = float(parts[1][:-1])
            except ValueError:
                size = 1.0
        if size > best_size:
            best, best_size = parts[0], size
    return best


def _int_attr(value: str | None) -> int | None:
    """Zahl aus einem width-/height-Attribut („300“, „300px“), sonst None."""
    match = re.match(r"\s*(\d+)", value or "")
    return int(match.group(1)) if match else None


# ---------------------------------------------------------------- HTML
class _PageParser(HTMLParser):
    """Sammelt Medien-Adressen, Links, Titel und Lizenz einer HTML-Seite."""

    def __init__(self, base: str) -> None:
        """``base``: Adresse der Seite (für relative Links, ``<base href>`` ersetzt sie)."""
        super().__init__(convert_charrefs=True)
        self.base = base
        self.title = ""
        self.license = ""
        self.media: list[tuple[str, str, dict[str, str | None]]] = []  # (url, Art, Attribute)
        self.links: list[str] = []
        self._in_title = False
        self._media_stack: list[str] = []  # offene <video>/<audio>

    def _add(self, link: str | None, hint: str, attrs: dict[str, str | None]) -> None:
        """Merkt sich eine Medien-Adresse (relativ zur Seite aufgelöst)."""
        full = urls.absolute(self.base, link or "")
        if full:
            self.media.append((full, hint, attrs))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Wertet die für Medien relevanten Elemente aus."""
        self._start(tag, dict(attrs))

    def _start(self, tag: str, attrs: dict[str, str | None]) -> None:
        """Ein Start-Element mit seinen Attributen als dict."""
        if tag == "base" and attrs.get("href"):
            self.base = urls.absolute(self.base, attrs["href"] or "") or self.base
        elif tag == "title":
            self._in_title = True
        elif tag == "img":
            srcset = attrs.get("srcset") or attrs.get("data-srcset")
            lazy = next((attrs[a] for a in _LAZY_ATTRS if attrs.get(a)), None)
            self._add(_largest_from_srcset(srcset) if srcset else lazy or attrs.get("src"),
                      "Bild", attrs)  # fmt: skip
        elif tag in ("video", "audio"):
            self._media_stack.append(tag)
            self._add(attrs.get("src"), "Video" if tag == "video" else "Audio", attrs)
            if attrs.get("poster"):
                self._add(attrs.get("poster"), "Bild", {})
        elif tag == "source":
            self._source(attrs)
        elif tag in ("a", "link"):
            self._link(tag, attrs)
        elif tag == "meta":
            prop = (attrs.get("property") or attrs.get("name") or "").lower()
            if prop in _META_KINDS:
                self._add(attrs.get("content"), _META_KINDS[prop], {})

    def _source(self, attrs: dict[str, str | None]) -> None:
        """``<source>`` in ``<picture>`` (srcset) bzw. ``<video>``/``<audio>`` (src)."""
        mime = (attrs.get("type") or "").lower()
        if attrs.get("srcset"):
            self._add(_largest_from_srcset(attrs["srcset"] or ""), "Bild", attrs)
            return
        if any(t in mime for t in _STREAM_TYPES):
            hint = "Stream"
        elif self._media_stack:
            hint = "Video" if self._media_stack[-1] == "video" else "Audio"
        else:
            hint = "Video" if mime.startswith("video") else "Audio" if mime else ""
        self._add(attrs.get("src"), hint, attrs)

    def _link(self, tag: str, attrs: dict[str, str | None]) -> None:
        """Lizenz-, Bild- und normale Links."""
        href = attrs.get("href") or ""
        rel = (attrs.get("rel") or "").lower().split()
        if "license" in rel and href and not self.license:
            self.license = license_from_url(urls.absolute(self.base, href) or href)
        elif "creativecommons.org/" in href.lower() and not self.license:
            self.license = license_from_url(href)
        if tag == "link":
            if "image_src" in rel:
                self._add(href, "Bild", {})
            return
        full = urls.absolute(self.base, href)
        if full:
            self.links.append(full)

    def handle_endtag(self, tag: str) -> None:
        """Schließt ``<title>`` bzw. ``<video>``/``<audio>``."""
        if tag == "title":
            self._in_title = False
        elif tag in ("video", "audio") and self._media_stack:
            self._media_stack.pop()

    def handle_data(self, data: str) -> None:
        """Text des ``<title>``."""
        if self._in_title:
            self.title = (self.title + data).strip()


def _script_urls(text: str, cfg: Config) -> list[str]:
    """Absolute Adressen von Videos, Audio und Streams im Seitentext (Skripte, JSON),
    auch mit „\\/“ geschrieben."""
    exts = sorted(cfg.stream_exts | cfg.video_exts | cfg.audio_exts)
    if not exts:
        return []
    pattern = re.compile(
        r"https?:(?:\\?/){2}(?:[^\s\"'<>()\\]|\\/)+?\.(?:" + "|".join(map(re.escape, exts)) + r")"
        r"(?:\?[^\s\"'<>()\\]*)?(?=[\s\"'<>()\\]|$)",
        re.IGNORECASE,
    )
    return [m.group(0).replace("\\/", "/") for m in pattern.finditer(text)]


def parse_page(html: str, page_url: str, cfg: Config) -> tuple[str, list[Found], list[str], int]:
    """Wertet eine Seite aus: (Titel, Funde, Links, Anzahl zu kleiner Bilder)."""
    parser = _PageParser(page_url)
    try:
        parser.feed(html)
        parser.close()
    except Exception as exc:  # noqa: BLE001 - kaputtes HTML: bisher Gefundenes behalten
        _log.debug("HTML von %s nicht vollständig lesbar: %s", page_url, exc)
    found: list[Found] = []
    small = 0
    for url, hint, attrs in parser.media:
        kind = classify(url, cfg, hint)
        if not kind:
            continue
        width, height = _int_attr(attrs.get("width")), _int_attr(attrs.get("height"))
        if kind == "Bild" and _too_small(width, height, cfg):
            small += 1
            continue
        text = (attrs.get("alt") or attrs.get("title") or "").strip()
        found.append(
            Found(url, kind, page_url, urls.file_name(url), text, width, height, parser.license)
        )
    links: list[str] = []
    for link in parser.links:
        kind = classify(link, cfg)
        if kind:
            found.append(Found(link, kind, page_url, urls.file_name(link), license=parser.license))
        else:
            links.append(link)
    for url in _script_urls(html, cfg):
        kind = classify(url, cfg)
        if kind:
            found.append(Found(url, kind, page_url, urls.file_name(url), license=parser.license))
    found = [replace(f, via=VIA_FFMPEG) if f.kind == "Stream" else f for f in found]
    return parser.title, found, links, small


def _too_small(width: int | None, height: int | None, cfg: Config) -> bool:
    """True, wenn eine aus dem HTML bekannte Bildgröße unter der Mindestgröße liegt."""
    return (width is not None and width < cfg.min_width) or (
        height is not None and height < cfg.min_height
    )


# ---------------------------------------------------------------- Netz
def fetch_page(url: str, cfg: Config) -> tuple[str, str]:
    """Ruft eine Seite ab: (endgültige Adresse nach Weiterleitungen, HTML-Text). Kein
    HTML (z. B. ein Bild) ergibt leeren Text."""
    request = urllib.request.Request(
        url, headers={"User-Agent": cfg.user_agent, "Accept": "text/html,*/*;q=0.8"}
    )
    with urllib.request.urlopen(request, timeout=cfg.timeout_s) as response:
        final = response.geturl()
        ctype = response.headers.get_content_type()
        if ctype not in ("text/html", "application/xhtml+xml"):
            return final, ""
        data = response.read(_MAX_PAGE_BYTES)
        charset = response.headers.get_content_charset() or _meta_charset(data) or "utf-8"
    try:
        return final, data.decode(charset, errors="replace")
    except LookupError:
        return final, data.decode("utf-8", errors="replace")


def _meta_charset(data: bytes) -> str:
    """Zeichensatz aus ``<meta charset=…>`` am Anfang der Seite."""
    match = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:4096], re.IGNORECASE)
    return match.group(1).decode("ascii") if match else ""


class _Robots:
    """robots.txt je Host, einmal abgerufen; nicht lesbar = alles erlaubt."""

    def __init__(self, cfg: Config) -> None:
        """Leerer Zwischenspeicher."""
        self._cfg = cfg
        self._parsers: dict[str, urllib.robotparser.RobotFileParser | None] = {}

    def allowed(self, url: str) -> bool:
        """True, wenn die robots.txt des Hosts die Adresse für unsere Kennung erlaubt."""
        if not self._cfg.robots:
            return True
        parts = urlsplit(url)
        key = f"{parts.scheme}://{parts.netloc}"
        if key not in self._parsers:
            parser: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser(
                key + "/robots.txt"
            )
            try:
                request = urllib.request.Request(
                    key + "/robots.txt", headers={"User-Agent": self._cfg.user_agent}
                )
                with urllib.request.urlopen(request, timeout=self._cfg.timeout_s) as response:
                    lines = response.read(512 * 1024).decode("utf-8", errors="replace")
                assert parser is not None
                parser.parse(lines.splitlines())
            except Exception:  # noqa: BLE001 - keine/kaputte robots.txt: keine Einschränkung
                parser = None
            self._parsers[key] = parser
        parser = self._parsers[key]
        return parser is None or parser.can_fetch(self._cfg.user_agent, url)


def ytdlp_probe(url: str, cfg: Config, *, cancel: threading.Event | None = None) -> list[Found]:
    """Fragt yt-dlp, welche Videos es auf der Seite findet (ohne herunterzuladen).
    Fehlt yt-dlp oder kennt es die Seite nicht, ist die Liste leer."""
    cmd = [cfg.ytdlp, "-J", "--flat-playlist", "--no-warnings", "--encoding", "utf-8"]
    cmd += ["--user-agent", cfg.user_agent]
    try:
        proc = subprocess.Popen(
            [*cmd, url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
        )
    except OSError as exc:
        _log.debug("yt-dlp nicht startbar: %s", exc)
        return []
    try:
        out, _err = proc.communicate(timeout=max(cfg.timeout_s, 30) * 2)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return []
    if proc.returncode != 0 or (cancel is not None and cancel.is_set()):
        return []
    try:
        info = json.loads(out)
    except json.JSONDecodeError:
        return []
    entries = info.get("entries") or [info]
    result: list[Found] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        target = entry.get("webpage_url") or entry.get("url") or url
        title = str(entry.get("title") or info.get("title") or "video")
        width, height = entry.get("width"), entry.get("height")
        result.append(
            Found(
                str(target),
                "Video",
                url,
                urls.safe_name(title),
                title,
                width if isinstance(width, int) else None,
                height if isinstance(height, int) else None,
                str(entry.get("license") or ""),
                VIA_YTDLP,
            )
        )
    return result


def scan(
    start_url: str,
    cfg: Config,
    *,
    pages: list[str] | None = None,
    progress: Callable[[str], None] | None = None,
    cancel: threading.Event | None = None,
) -> ScanResult:
    """Durchsucht ``start_url`` bzw. die Seiten eines Seitenbereichs (``pages``, /F16/)
    und – bis zur eingestellten Tiefe – verlinkte Seiten derselben Domain. Wirft
    ``ScanError``, wenn keine der Startseiten abrufbar ist."""
    report = progress or (lambda _t: None)
    stop = cancel or threading.Event()
    result = ScanResult(start_url)
    robots = _Robots(cfg)
    starts = pages or [start_url]
    start_host = urls.host(starts[0])
    queue: list[tuple[str, int]] = [(url, 0) for url in starts]
    seen_pages = set(starts)
    seen_items: set[str] = set()
    limit = max(cfg.max_pages, len(starts))
    start_errors: list[str] = []

    while queue and len(result.pages) < limit:
        if stop.is_set():
            result.cancelled = True
            break
        page, depth = queue.pop(0)
        is_start = page in starts
        if not robots.allowed(page):
            if is_start:
                start_errors.append("robots.txt der Seite verbietet das Durchsuchen.")
            continue
        report(f"Seite {len(result.pages) + 1}: {page}")
        try:
            final, html = fetch_page(page, cfg)
        except Exception as exc:  # noqa: BLE001 - Netz-/HTTP-Fehler je Seite sammeln
            if is_start:
                start_errors.append(f"Seite nicht abrufbar: {exc}")
            result.errors.append(f"{page}: {exc}")
            continue
        result.pages.append(final)
        if not html:
            if is_start:  # Adresse zeigt direkt auf eine Datei
                kind = classify(final, cfg)
                if kind and final not in seen_items:
                    seen_items.add(final)
                    result.items.append(Found(final, kind, final, urls.file_name(final)))
            continue
        title, found, links, small = parse_page(html, final, cfg)
        if not result.title:
            result.title = title
        result.skipped_small += small
        for item in found:
            if item.url not in seen_items:
                seen_items.add(item.url)
                result.items.append(item)
        if depth < cfg.depth:
            for link in links:
                if link not in seen_pages and urls.host(link) == start_host:
                    seen_pages.add(link)
                    queue.append((link, depth + 1))

    if queue and len(result.pages) >= limit and not stop.is_set():
        result.limits.append(
            f"Höchstzahl der Seiten je Suche erreicht ({limit}, Einstellung "
            f"„Suche → Max. Seiten“). {len(queue)} weitere verlinkte "
            f"{'Seite wurde' if len(queue) == 1 else 'Seiten wurden'} nicht durchsucht."
        )
    if not result.pages and start_errors and not stop.is_set():
        raise ScanError(start_errors[0])
    if cfg.use_ytdlp and not stop.is_set():
        report("yt-dlp prüft die Seite …")
        for page in starts:
            if stop.is_set():
                break
            for item in ytdlp_probe(page, cfg, cancel=stop):
                if item.url not in seen_items:
                    seen_items.add(item.url)
                    result.items.append(item)
    result.cancelled = result.cancelled or stop.is_set()
    return result
