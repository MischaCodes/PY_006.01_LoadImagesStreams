"""Adressen normalisieren und Dateinamen daraus ableiten (ohne Netz, ohne Qt).

``normalize`` legt fest, wann zwei eingegebene Adressen dieselbe Seite sind – darauf
beruht der Ausschluss von Duplikaten in der Datenbank (/F12/).
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

_DEFAULT_PORTS = {"http": 80, "https": 443}
PAGE_PLACEHOLDER = "{page}"
_UNSAFE = re.compile(r'[\x00-\x1f<>:"/\\|?*]+')
# Gerätenamen, die Windows als Dateinamen nicht zulässt – auch mit Endung („con.jpg“)
_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL"] + [f"{d}{i}" for d in ("COM", "LPT") for i in range(1, 10)]
)


def normalize(url: str) -> str:
    """Einheitliche Schreibweise einer Adresse: ohne Leerraum, „https://“ ergänzt, wenn
    das Schema fehlt, Schema und Host klein, Standard-Port und Anker (#…) entfernt, leerer
    Pfad als „/“. Groß-/Kleinschreibung in Pfad und Abfrage bleibt (sie kann zählen)."""
    text = url.strip()
    if not text:
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text):
        text = "https://" + text.lstrip("/")
    parts = urlsplit(text)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    netloc = host
    if parts.port is not None and parts.port != _DEFAULT_PORTS.get(scheme):
        netloc = f"{host}:{parts.port}"
    if parts.username:
        netloc = f"{parts.username}@{netloc}"
    return urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


def with_page(url: str, param: str, number: int) -> str:
    """Adresse für Seite ``number`` einer Bildergalerie (/F16/): Steht „{page}“ in der
    Adresse, wird es ersetzt (z. B. ``…/page/{page}/``), sonst der Abfrage-Parameter
    ``param`` gesetzt bzw. ergänzt (``…?q=x&page=3``)."""
    if PAGE_PLACEHOLDER in url:
        return url.replace(PAGE_PLACEHOLDER, str(number))
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != param]
    query.append((param, str(number)))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def page_urls(url: str, param: str, first: int, last: int) -> list[str]:
    """Adressen der Seiten ``first`` bis ``last`` (siehe ``with_page``)."""
    return [with_page(url, param, n) for n in range(first, last + 1)]


def is_http(url: str) -> bool:
    """True für http- und https-Adressen."""
    return urlsplit(url).scheme.lower() in ("http", "https")


def absolute(base: str, link: str) -> str:
    """Link einer Seite als absolute Adresse ohne Anker; leer bei data:/javascript: o. ä."""
    link = link.strip().replace("\\/", "/")
    if not link or link.startswith(("data:", "javascript:", "mailto:", "tel:", "blob:", "#")):
        return ""
    full = urljoin(base, link)
    if not is_http(full):
        return ""
    parts = urlsplit(full)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def host(url: str) -> str:
    """Hostname ohne „www.“ (für Unterordner und den Vergleich „gleiche Domain“)."""
    name = (urlsplit(url).hostname or "").lower()
    return name.removeprefix("www.")


def extension(url: str) -> str:
    """Dateiendung des Pfads in Kleinbuchstaben ohne Punkt („“, wenn keine)."""
    suffix = PurePosixPath(unquote(urlsplit(url).path)).suffix
    return suffix[1:].lower() if suffix else ""


def file_name(url: str) -> str:
    """Dateiname aus dem letzten Pfadteil (dekodiert, bereinigt), sonst „datei“."""
    name = PurePosixPath(unquote(urlsplit(url).path)).name
    return safe_name(name) or "datei"


def safe_name(name: str, max_len: int = 150) -> str:
    """Dateiname ohne Zeichen, die Linux oder Windows verbieten, gekürzt (Endung bleibt);
    ein unter Windows reservierter Gerätename bekommt ein „_“ davor."""
    cleaned = _UNSAFE.sub("_", name).strip(" .")
    if cleaned.split(".", 1)[0].upper() in _RESERVED:
        cleaned = "_" + cleaned
    if len(cleaned) <= max_len:
        return cleaned
    stem, dot, ext = cleaned.rpartition(".")
    if dot and 0 < len(ext) <= 10:
        return stem[: max_len - len(ext) - 1] + "." + ext
    return cleaned[:max_len]
