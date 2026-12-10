"""Lädt gefundene Dateien herunter (/F40/–/F56/). Ohne GUI, aber mit ``QImageReader``
für die Bildgröße.

Drei Wege je nach ``Found.via``:

* **direkt** – HTTP-Abruf in eine ``.part``-Datei, dabei SHA-256 berechnen; erst
  danach Mindestgröße, Bildgröße und Duplikate prüfen und umbenennen;
* **ffmpeg** – HLS-/DASH-Streams (``.m3u8``/``.mpd``) ohne Neukodierung in eine
  mp4-Datei kopieren;
* **yt-dlp** – eingebettete Videos, die yt-dlp bei der Suche gemeldet hat.

Videos landen immer als mp4 (/F53/): Ein direkt geladenes Video in anderem Format
packt ffmpeg um (``-c copy``), nur wenn das scheitert, wird neu kodiert (H.264/AAC).
Ohne ffmpeg bleibt das Original mit Hinweis in der Statusspalte. Jede Art hat ihren
eigenen Ordner (/F45/, ``kind_folder``).

Duplikate (/F50/): ``Known`` enthält die Datei-Adressen und Prüfsummen aus der
Datenbank und wächst während eines Laufs mit, damit auch zwei Adressen mit gleichem
Inhalt im selben Lauf nur einmal gespeichert werden.
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
import subprocess
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from http.client import HTTPResponse
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote

from PySide6.QtGui import QImageReader

from app import urls
from app.config import VIDEO_FORMAT, Config
from app.debug import get_logger
from app.scanner import VIA_FFMPEG, VIA_YTDLP, Found

_log = get_logger("downloader")
_CHUNK = 64 * 1024
_RETRY_CODES = (429, 503)
_MAX_WAIT_S = 60.0

LOADED = "geladen"
SKIPPED_KNOWN = "schon geladen"
SKIPPED_EXISTS = "vorhanden"
TOO_SMALL = "zu klein"
CANCELLED = "abgebrochen"
FAILED = "Fehler"


@dataclass
class Outcome:
    """Ergebnis für eine Datei."""

    status: str  # siehe Konstanten oben
    path: Path | None = None
    size: int = 0
    sha256: str = ""
    message: str = ""

    @property
    def text(self) -> str:
        """Status samt Erklärung für die Tabelle."""
        return f"{self.status}: {self.message}" if self.message else self.status


@dataclass
class Known:
    """Schon geladene Adressen und Prüfsummen (aus der Datenbank plus aktueller Lauf)."""

    urls: set[str] = field(default_factory=set)
    hashes: dict[str, str] = field(default_factory=dict)  # sha256 -> Pfad
    lock: threading.Lock = field(default_factory=threading.Lock)

    def claim_hash(self, sha: str, path: Path) -> str | None:
        """Merkt sich eine Prüfsumme; liefert den Pfad, falls es sie schon gab."""
        with self.lock:
            if sha in self.hashes:
                return self.hashes[sha]
            self.hashes[sha] = str(path)
            return None


def kind_folder(cfg: Config, kind: str | None) -> Path:
    """Ordner einer Art laut Einstellung: Name unter dem Zielordner, voller Pfad (auch
    ``~/…``) wie angegeben, leer bzw. ohne Art der Zielordner selbst."""
    name = cfg.kind_dirs.get(kind, "") if kind else ""
    if not name:
        return cfg.target_dir
    path = Path(name).expanduser()
    return path if path.is_absolute() else cfg.target_dir / path


def target_folder(
    cfg: Config, page_url: str, kind: str | None = None, today: date | None = None
) -> Path:
    """Ordner für die Dateien einer Art von einer Seite: Ordner der Art, darunter der
    Unterordner nach der Einstellung „Unterordner“."""
    base = kind_folder(cfg, kind)
    domain = urls.safe_name(urls.host(page_url)) or "seite"
    if cfg.subfolder == "domain":
        return base / domain
    if cfg.subfolder == "domain_datum":
        return base / f"{domain}_{(today or date.today()).isoformat()}"
    return base


def free_path(
    folder: Path, name: str, policy: str, reserved: set[Path] | None = None
) -> Path | None:
    """Zielpfad für ``name`` nach der Einstellung „Vorhandene Datei“: bei „nummerieren“
    name-2.ext usw., bei „ueberspringen“ ``None`` für eine vorhandene Datei. ``reserved``
    enthält Pfade, die parallel laufende Downloads schon belegt haben."""
    taken = reserved if reserved is not None else set()
    path = folder / name
    if policy == "ueberschreiben":
        return path
    if not path.exists() and path not in taken:
        return path
    if policy == "ueberspringen":
        return None
    stem, suffix = path.stem, path.suffix
    number = 2
    while True:
        candidate = folder / f"{stem}-{number}{suffix}"
        if not candidate.exists() and candidate not in taken:
            return candidate
        number += 1


def _name_from_response(item: Found, headers: object) -> str:
    """Dateiname aus Content-Disposition, sonst aus der Adresse; fehlt die Endung,
    kommt sie aus dem Content-Type."""
    name = ""
    disposition = getattr(headers, "get", lambda _k, _d=None: None)("Content-Disposition") or ""
    match = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", disposition, re.IGNORECASE)
    if match:
        name = urls.safe_name(unquote(match.group(1)))
    name = name or item.name or urls.file_name(item.url)
    if "." not in name:
        ctype = getattr(headers, "get_content_type", lambda: "")()
        ext = mimetypes.guess_extension(ctype) or ""
        name += ".jpg" if ext == ".jpe" else ext
    return name


def image_too_small(path: Path, cfg: Config) -> bool:
    """True, wenn das Bild kleiner als die Mindestgröße ist (Größe aus dem Dateikopf;
    unlesbare Formate wie SVG gelten als groß genug)."""
    if not (cfg.min_width or cfg.min_height):
        return False
    size = QImageReader(str(path)).size()
    if not size.isValid():
        return False
    return size.width() < cfg.min_width or size.height() < cfg.min_height


class RetriesExhausted(OSError):
    """Server blieb überlastet, die eingestellte Zahl der Wiederholungen ist erreicht."""

    def __init__(self, code: int, retries: int) -> None:
        """Meldung mit HTTP-Code und Hinweis auf die Einstellung (/F25/)."""
        super().__init__(
            f"HTTP {code}, Höchstzahl der Wiederholungen erreicht ({retries}, Einstellung "
            "„Netz → Wiederholungen“)"
        )
        self.code = code


class Downloader:
    """Lädt einzelne Dateien; mehrere Threads dürfen ``download`` gleichzeitig aufrufen."""

    def __init__(self, cfg: Config, known: Known, cancel: threading.Event) -> None:
        """``known``: schon geladene Dateien, ``cancel``: Abbruch für alle Threads."""
        self.cfg = cfg
        self.known = known
        self.cancel = cancel
        self._reserved: set[Path] = set()
        self._reserve_lock = threading.Lock()

    def download(self, item: Found, progress: Callable[[str], None] | None = None) -> Outcome:
        """Lädt ``item``; ``progress(text)`` meldet den Fortschritt (aus diesem Thread)."""
        report = progress or (lambda _t: None)
        if self.cancel.is_set():
            return Outcome(CANCELLED)
        if self.cfg.skip_duplicates and item.url in self.known.urls:
            return Outcome(SKIPPED_KNOWN, message="gleiche Adresse")
        folder = target_folder(self.cfg, item.page, item.kind)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if item.via == VIA_YTDLP:
                return self._ytdlp(item, folder, report)
            if item.via == VIA_FFMPEG:
                return self._ffmpeg(item, folder, report)
            return self._direct(item, folder, report)
        except Exception as exc:  # noqa: BLE001 - jeder Fehler gehört in die Statusspalte
            _log.debug("Download %s gescheitert: %s", item.url, exc)
            return Outcome(FAILED, message=str(exc))

    # ------------------------------------------------------------ Pfade
    def _reserve(self, folder: Path, name: str) -> Path | None:
        """Freien Zielpfad bestimmen und für diesen Lauf belegen."""
        with self._reserve_lock:
            path = free_path(folder, name, self.cfg.existing, self._reserved)
            if path is not None:
                self._reserved.add(path)
            return path

    def _headers(self, item: Found) -> dict[str, str]:
        """HTTP-Kopfzeilen: Kennung und auf Wunsch die Seite als Referer."""
        headers = {"User-Agent": self.cfg.user_agent}
        if self.cfg.referer:
            headers["Referer"] = item.page
        return headers

    # ------------------------------------------------------------ direkt
    def _open(self, item: Found, report: Callable[[str], None]) -> HTTPResponse:
        """Öffnet die Adresse. Bei Überlastung des Servers (429/503) wird nach einer Pause
        (``Retry-After``, sonst 2, 4, 8 … s) bis zu ``retries`` Mal erneut versucht."""
        attempt = 0
        while True:
            request = urllib.request.Request(item.url, headers=self._headers(item))
            try:
                return urllib.request.urlopen(request, timeout=self.cfg.timeout_s)
            except HTTPError as exc:
                if exc.code not in _RETRY_CODES:
                    raise
                if attempt >= self.cfg.retries:
                    raise RetriesExhausted(exc.code, self.cfg.retries) from exc
                attempt += 1
                wait = _retry_after(exc.headers.get("Retry-After"), attempt)
                report(f"Server überlastet, Versuch {attempt + 1} in {wait:.0f} s")
                if self.cancel.wait(wait):
                    raise _Cancelled from exc

    def _direct(self, item: Found, folder: Path, report: Callable[[str], None]) -> Outcome:
        """HTTP-Abruf in eine .part-Datei, danach prüfen und umbenennen."""
        digest = hashlib.sha256()
        size = 0
        try:
            response = self._open(item, report)
        except _Cancelled:
            return Outcome(CANCELLED)
        with response:
            name = _name_from_response(item, response.headers)
            total = int(response.headers.get("Content-Length") or 0)
            if total and self.cfg.min_kb and total < self.cfg.min_kb * 1024:
                return Outcome(TOO_SMALL, message=f"{total // 1024} KB")
            part = folder / f".{urls.safe_name(name)}.{threading.get_ident()}.part"
            try:
                with part.open("wb") as out:
                    while chunk := response.read(_CHUNK):
                        if self.cancel.is_set():
                            raise _Cancelled
                        out.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
                        report(_percent(size, total))
                return self._finish_direct(
                    item, folder, name, part, (size, digest.hexdigest()), report
                )
            except _Cancelled:
                return Outcome(CANCELLED)
            finally:
                part.unlink(missing_ok=True)

    def _finish_direct(
        self,
        item: Found,
        folder: Path,
        name: str,
        part: Path,
        loaded: tuple[int, str],
        report: Callable[[str], None],
    ) -> Outcome:
        """Prüft die fertige .part-Datei (Größe, Duplikat) und benennt sie um, ein Video
        in anderem Format wird dabei zu mp4."""
        size, sha = loaded
        if self.cfg.min_kb and size < self.cfg.min_kb * 1024:
            return Outcome(TOO_SMALL, size=size, message=f"{size // 1024} KB")
        if item.kind == "Bild" and image_too_small(part, self.cfg):
            dims = QImageReader(str(part)).size()
            return Outcome(TOO_SMALL, size=size, message=f"{dims.width()}×{dims.height()}")
        suffix = Path(name).suffix
        convert = item.kind == "Video" and suffix.lower() != f".{VIDEO_FORMAT}"
        if convert:
            name = f"{Path(name).stem}.{VIDEO_FORMAT}"
        path = self._reserve(folder, name)
        if path is None:
            return Outcome(SKIPPED_EXISTS, path=folder / name, message=name)
        if self.cfg.skip_duplicates:
            twin = self.known.claim_hash(sha, path)
            if twin is not None:
                return Outcome(SKIPPED_KNOWN, size=size, sha256=sha, message=Path(twin).name)
        if convert:
            return self._convert_video(part, path, (sha, suffix), report)
        part.replace(path)
        return Outcome(LOADED, path, size, sha)

    def _convert_video(
        self, part: Path, path: Path, origin: tuple[str, str], report: Callable[[str], None]
    ) -> Outcome:
        """Geladenes Video nach mp4: erst umpacken, sonst neu kodieren. Ohne ffmpeg oder
        wenn beides scheitert, bleibt das Original unter seiner Endung."""
        sha, suffix = origin  # Prüfsumme und Endung des Originals
        tmp = path.with_name(f".{path.stem}.conv.{VIDEO_FORMAT}")
        base = [self.cfg.ffmpeg, "-nostdin", "-y", "-loglevel", "error", "-i", str(part)]
        tries = [
            ("umpacken", ["-map", "0:v?", "-map", "0:a?", "-c", "copy"]),
            ("umwandeln", ["-map", "0:v?", "-map", "0:a?", "-c:v", "libx264",
                           "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "160k"]),
        ]  # fmt: skip
        problem = ""
        for label, args in tries:
            try:
                outcome = self._run_tool(
                    [*base, *args, "-movflags", "+faststart", str(tmp)],
                    tmp,
                    path,
                    lambda t, label=label: report(f"in mp4 {label}: {t}"),
                )
            except OSError as exc:  # ffmpeg nicht gefunden
                problem = f"ffmpeg fehlt ({exc.strerror or exc})"
                break
            if outcome.status != FAILED:
                outcome.sha256 = sha
                return outcome
            problem = outcome.message
        original = self._reserve(path.parent, f"{path.stem}{suffix}")
        if original is None:
            return Outcome(SKIPPED_EXISTS, message=path.name)
        part.replace(original)
        return Outcome(LOADED, original, original.stat().st_size, sha,
                       message=f"nicht in mp4 umgewandelt: {problem}")  # fmt: skip

    # ------------------------------------------------------------ Streams
    def _ffmpeg(self, item: Found, folder: Path, report: Callable[[str], None]) -> Outcome:
        """HLS/DASH ohne Neukodierung in eine Videodatei kopieren."""
        stem = Path(item.name or urls.file_name(item.url)).stem or "stream"
        if stem in ("index", "master", "playlist", "manifest", "chunklist"):
            stem = f"{urls.safe_name(urls.host(item.page))}_{stem}"
        path = self._reserve(folder, f"{stem}.{VIDEO_FORMAT}")
        if path is None:
            return Outcome(SKIPPED_EXISTS, message=f"{stem}.{VIDEO_FORMAT}")
        headers = "".join(f"{k}: {v}\r\n" for k, v in self._headers(item).items())
        tmp = path.with_name(f".{path.stem}.part{path.suffix}")
        cmd = [
            self.cfg.ffmpeg, "-nostdin", "-y", "-loglevel", "error",
            "-headers", headers, "-i", item.url, "-map", "0:v?", "-map", "0:a?",
            "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart",
        ]  # fmt: skip
        return self._run_tool([*cmd, str(tmp)], tmp, path, report)

    def _ytdlp(self, item: Found, folder: Path, report: Callable[[str], None]) -> Outcome:
        """Video über yt-dlp laden; den Dateinamen meldet yt-dlp selbst."""
        template = str(folder / "%(title).150B [%(id)s].%(ext)s")
        cmd = [
            self.cfg.ytdlp, "--no-playlist", "--newline", "--no-simulate", "--encoding", "utf-8",
            "--print", "after_move:filepath", "--user-agent", self.cfg.user_agent,
            "-o", template, "--ffmpeg-location", self.cfg.ffmpeg,
            # mp4-Quellen bevorzugen, sonst nach mp4 umwandeln (/F53/)
            "-S", "ext:mp4:m4a", "--merge-output-format", VIDEO_FORMAT,
            "--recode-video", VIDEO_FORMAT,
        ]  # fmt: skip
        if self.cfg.existing == "ueberschreiben":
            cmd.append("--force-overwrites")
        proc = subprocess.Popen(
            [*cmd, item.url],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        final = ""
        last = ""
        assert proc.stdout is not None
        for line in proc.stdout:
            if self.cancel.is_set():
                proc.terminate()
                proc.wait()
                return Outcome(CANCELLED)
            line = line.strip()
            match = re.search(r"\[download\]\s+([\d.]+%)", line)
            if match:
                report(match.group(1))
            elif line.startswith("/") or (line and Path(line).is_absolute()):
                final = line
            elif line:
                last = line
        proc.wait()
        if proc.returncode != 0 or not final:
            return Outcome(FAILED, message=last or f"yt-dlp Rückgabewert {proc.returncode}")
        path = Path(final)
        return Outcome(LOADED, path, path.stat().st_size if path.exists() else 0)

    def _run_tool(
        self, cmd: list[str], tmp: Path, path: Path, report: Callable[[str], None]
    ) -> Outcome:
        """Startet ffmpeg, meldet die wachsende Dateigröße, benennt bei Erfolg um."""
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            while proc.poll() is None:
                if self.cancel.is_set():
                    proc.terminate()
                    proc.wait()
                    return Outcome(CANCELLED)
                if tmp.exists():
                    report(f"{tmp.stat().st_size / 1_048_576:.1f} MB")
                time.sleep(0.5)
            _out, err = proc.communicate()
            if proc.returncode != 0 or not tmp.exists():
                message = (err or "").strip().splitlines()
                return Outcome(FAILED, message=message[-1] if message else "ffmpeg gescheitert")
            tmp.replace(path)
            return Outcome(LOADED, path, path.stat().st_size)
        finally:
            tmp.unlink(missing_ok=True)


class _Cancelled(Exception):
    """Abbruch mitten im Herunterladen."""


def _retry_after(header: str | None, attempt: int) -> float:
    """Pause vor dem nächsten Versuch: ``Retry-After`` in Sekunden, sonst 2, 4, 8 … s,
    höchstens 60 s."""
    try:
        seconds = float(header) if header else 0.0
    except ValueError:
        seconds = 0.0
    return min(seconds or 2.0**attempt, _MAX_WAIT_S)


def _percent(done: int, total: int) -> str:
    """Fortschritt als „42 %“ bzw. „3.1 MB“, wenn die Gesamtgröße fehlt."""
    if total:
        return f"{done * 100 // total} %"
    return f"{done / 1_048_576:.1f} MB"
