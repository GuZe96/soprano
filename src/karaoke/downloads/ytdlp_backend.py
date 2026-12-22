"""Ricerca e download da YouTube con yt-dlp (+ FFmpeg + Deno).

I termini di YouTube vietano i download non autorizzati: usare solo contenuti per cui si ha il diritto
o il permesso.
"""
from __future__ import annotations

import glob
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Callable, Protocol

from karaoke import deps
from karaoke.i18n import tr
from karaoke.updates import _retry, parse_version

# a parità di righe H.264, che ogni PC decodifica con la scheda video: YouTube darebbe AV1, tutto sul processore
VIDEO_SORT = ["res:1080", "vcodec:h264"]
PACKAGES = ("yt_dlp", "yt_dlp_ejs")
UPDATED = "yt-dlp-"  # + versione: cartella accanto a FFmpeg, scritta da «Aggiorna downloader» quando si usa l'exe
_loading = threading.Lock()
YT_URL = re.compile(r"^(https?://)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/\S+$", re.I)
NOT_ORIGINAL = re.compile(r"karaoke|instrumental|strumentale|backing track", re.I)


def thumb_url(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{6,})", url)
    return f"https://i.ytimg.com/vi/{m.group(1)}/mqdefault.jpg" if m else ""


def is_youtube_url(text: str) -> bool:
    return bool(YT_URL.match(text.strip()))


class Cancelled(Exception):
    pass


class DownloadError(Exception):
    """Errore già scritto in modo leggibile per l'utente."""


@dataclass(frozen=True)
class SearchResult:
    title: str
    duration: int | None  # secondi
    channel: str
    url: str

    @property
    def duration_text(self) -> str:
        if not self.duration:
            return "?"
        m, s = divmod(int(self.duration), 60)
        return f"{m}:{s:02d}"


class Downloader(Protocol):
    def search(self, query: str, limit: int = 8) -> list[SearchResult]: ...
    def info(self, url: str) -> SearchResult: ...
    def download(self, url: str, dest_dir: Path, base_name: str,
                 progress: Callable[[float, str], None], cancelled: Callable[[], bool],
                 fmt: str = "video", height: int = 0) -> Path: ...


def find_versions(downloader: Downloader, text: str) -> dict[str, list[SearchResult]]:
    """Versioni karaoke e originali di un titolo, o il solo video di un link."""
    if is_youtube_url(text):
        return {"karaoke": [downloader.info(text)], "original": []}
    with ThreadPoolExecutor(2) as pool:  # le due ricerche partono insieme
        k, o = pool.submit(downloader.search, f"{text} karaoke"), pool.submit(downloader.search, text)
        basi = k.result()  # YouTube ci mette anche video normali: se ci sono basi vere, solo quelle
        return {"karaoke": [r for r in basi if NOT_ORIGINAL.search(r.title)] or basi,
                "original": [r for r in o.result() if not NOT_ORIGINAL.search(r.title)]}


def video_format(height: int = 0) -> str:
    cap = f"[height<={int(height)}]" if height else ""
    return f"bv*{cap}[ext=mp4]+ba[ext=m4a]/bv*{cap}+ba/b{cap}/b"


def friendly_error(exc: BaseException) -> str:
    """Traduce gli errori di yt-dlp in frasi comprensibili."""
    t = str(exc).lower()
    rules = [
        (("http error 403", "http error 429"), tr("Il sito ha rifiutato la richiesta: riprova più tardi, o usa «Aggiorna downloader».")),
        (("unable to download webpage", "getaddrinfo", "network is unreachable", "timed out",
          "connection reset", "name or service", "failed to resolve", "urlopen error", "connection aborted"),
         tr("Nessuna connessione a internet (o il sito non risponde).")),
        (("video unavailable", "this video is not available", "no longer available", "has been removed",
          "private video"), tr("Il video non è più disponibile.")),
        (("sign in to confirm your age", "age-restricted", "confirm your age"),
         tr("Il video richiede l'accesso per l'età: non si può scaricare.")),
        (("sign in to confirm", "not a bot"), tr("YouTube chiede un controllo: riprova più tardi.")),
        (("copyright", "blocked it on copyright", "not made this video available in your country"),
         tr("Il video è bloccato (diritti o paese).")),
        (("ffmpeg", "ffprobe"), tr("FFmpeg non trovato: serve per unire audio e video.")),
        (("deno", "javascript runtime", "js runtime", "n challenge", "signature"),
         tr("Motore JavaScript (Deno) mancante o downloader da aggiornare: usa «Aggiorna downloader».")),
        (("unsupported url",), tr("Indirizzo non supportato.")),
        (("no space left", "errno 28"), tr("Spazio su disco esaurito.")),
    ]
    for keys, msg in rules:
        if any(k in t for k in keys):
            return msg
    first = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    return tr("Download non riuscito: {}", first[:160])


def find_deno() -> str | None:
    if found := deps.tool("deno"):
        return found
    try:
        import deno
        return deno.find_deno_bin()
    except Exception:
        return None


def _updated() -> list[tuple[tuple[int, ...], Path]]:
    """Le versioni scaricate da _update_exe, la più nuova per ultima."""
    return sorted((parse_version(p.name.removeprefix(UPDATED)), p) for p in deps.bin_dir().glob(UPDATED + "*"))


def youtube_dl():
    """yt_dlp.YoutubeDL. YouTube cambia spesso e l'exe contiene yt-dlp com'era quando è stato fatto: se ne è arrivato uno più
    nuovo si usa quello, e se non parte si butta via e si torna a quello incluso."""
    with _loading:
        if getattr(sys, "frozen", False) and "yt_dlp" not in sys.modules:
            found = _updated()
            for version, folder in found:
                if version > parse_version(metadata.version("yt-dlp")) and folder == found[-1][1]:
                    sys.path.insert(0, str(folder))
                    try:
                        import yt_dlp  # noqa: F401
                        continue
                    except Exception:
                        sys.path.remove(str(folder))
                        for m in [m for m in sys.modules if m.partition(".")[0] in PACKAGES]:
                            del sys.modules[m]
                shutil.rmtree(folder, ignore_errors=True)
        from yt_dlp import YoutubeDL
    return YoutubeDL


class YtDlpDownloader:
    def _opts(self, **extra) -> dict:
        deno = find_deno()
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 20,
                "retries": 3, "ignoreerrors": False, **extra}
        if deno:
            opts["js_runtimes"] = {"deno": {"path": deno}}
        ff = deps.tool("ffmpeg")
        if ff:
            opts["ffmpeg_location"] = str(Path(ff).parent)
        return opts

    @staticmethod
    def _result(e: dict) -> SearchResult:
        url = e.get("webpage_url") or e.get("url") or ""
        if url and not url.startswith("http") and e.get("id"):
            url = f"https://www.youtube.com/watch?v={e['id']}"
        return SearchResult(e.get("title") or "?", int(e["duration"]) if e.get("duration") else None,
                            e.get("channel") or e.get("uploader") or "", url)

    def search(self, query: str, limit: int = 8) -> list[SearchResult]:
        YoutubeDL = youtube_dl()
        try:
            with YoutubeDL(self._opts(extract_flat=True)) as y:
                data = y.extract_info(f"ytsearch{limit}:{query}", download=False)
        except Exception as e:
            raise DownloadError(friendly_error(e)) from e
        return [self._result(e) for e in (data or {}).get("entries", []) if e]

    def info(self, url: str) -> SearchResult:
        YoutubeDL = youtube_dl()
        try:
            with YoutubeDL(self._opts()) as y:
                return self._result(y.extract_info(url, download=False))
        except Exception as e:
            raise DownloadError(friendly_error(e)) from e

    def download(self, url, dest_dir, base_name, progress, cancelled, fmt="video", height=0) -> Path:
        YoutubeDL = youtube_dl()
        dest_dir.mkdir(parents=True, exist_ok=True)

        def hook(d):
            if cancelled():
                raise Cancelled()
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                frac = (d.get("downloaded_bytes") or 0) / total if total else 0.0
                eta = d.get("eta")
                progress(frac, f"{frac * 100:.0f}%" + (tr(", ancora {} s", int(eta)) if eta is not None else ""))
            elif d.get("status") == "finished":
                progress(1.0, tr("elaborazione…"))

        common = dict(outtmpl=str(dest_dir / f"{base_name}.%(ext)s"), progress_hooks=[hook], continuedl=True)
        if fmt == "mp3":
            opts = self._opts(format="bestaudio/best", postprocessors=[
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}], **common)
        else:
            opts = self._opts(format=video_format(height), format_sort=VIDEO_SORT, merge_output_format="mp4", **common)
        try:
            with YoutubeDL(opts) as y:
                y.download([url])
        except Cancelled:
            raise
        except Exception as e:
            if cancelled():
                raise Cancelled() from e
            raise DownloadError(friendly_error(e)) from e
        # accanto possono esserci i pezzi di un download interrotto («nome.f137.mp4»)
        files = [p for p in dest_dir.glob(f"{glob.escape(base_name)}.*")
                 if p.stem == base_name and p.suffix not in (".part", ".ytdl")]
        if not files:
            raise DownloadError(tr("Download terminato ma il file non c'è."))
        wanted = dest_dir / f"{base_name}.{'mp3' if fmt == 'mp3' else 'mp4'}"
        return wanted if wanted in files else max(files, key=lambda p: p.stat().st_mtime)


def _pypi(name: str) -> dict:
    req = urllib.request.Request(f"https://pypi.org/pypi/{name}/json", headers={"User-Agent": deps.UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _update_exe() -> str:
    """Nell'exe non c'è pip: si scaricano gli stessi pacchetti, da PyPI e con la loro impronta."""
    data = _pypi("yt-dlp")
    info = data["info"]
    if parse_version(info["version"]) <= max([parse_version(metadata.version("yt-dlp")), *(v for v, _p in _updated())]):
        return tr("Il downloader è già l'ultimo (yt-dlp {}).", info["version"])
    python = re.search(r">=\s*3\.(\d+)", info["requires_python"] or "")
    if python and sys.version_info[1] < int(python[1]):
        raise DownloadError(tr("Per il downloader nuovo serve una versione più recente di Soprano."))
    wanted = [data]
    if ejs := re.search(r"yt-dlp-ejs==([\w.]+)", " ".join(info["requires_dist"] or [])):  # il suo componente per YouTube
        wanted.append(_pypi(f"yt-dlp-ejs/{ejs[1]}"))
    deps.bin_dir().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=UPDATED, dir=deps.bin_dir()) as tmp:
        new, archive = Path(tmp) / "nuovo", Path(tmp) / "pacchetto.zip"
        for d in wanted:
            wheel = next(u for u in d["urls"] if u["packagetype"] == "bdist_wheel")
            deps.download(wheel["url"], archive, wheel["digests"]["sha256"], lambda _n: None, lambda: False)
            with zipfile.ZipFile(archive) as z:
                z.extractall(new, [n for n in z.namelist() if n.split("/")[0] in PACKAGES])
        _retry(new.rename, deps.bin_dir() / (UPDATED + info["version"]))
    return tr("Downloader aggiornato (yt-dlp {}): vale dalla prossima apertura di Soprano.", info["version"])


def update_downloader() -> str:
    """«Aggiorna downloader»: aggiorna yt-dlp e il suo componente per YouTube. Ritorna il messaggio da mostrare."""
    if getattr(sys, "frozen", False):
        try:
            with _loading:  # chi cerca intanto aspetta la versione nuova
                return _update_exe()
        except deps.DepsError as e:
            raise DownloadError(str(e)) from e
        except (OSError, ValueError, LookupError, StopIteration, zipfile.BadZipFile) as e:
            raise DownloadError(friendly_error(e)) from e
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise DownloadError(tr("Aggiornamento non riuscito: {}", (r.stderr.strip().splitlines() or ["?"])[-1]))
    out = subprocess.run([sys.executable, "-c", "import yt_dlp;print(yt_dlp.version.__version__)"],
                         capture_output=True, text=True)
    return tr("Downloader aggiornato (yt-dlp {}): vale dalla prossima apertura di Soprano.", out.stdout.strip())
