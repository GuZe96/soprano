"""Importazione di file, cartelle e ZIP nella libreria. Gli originali non si toccano (si copia)."""
from __future__ import annotations

import glob
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

from karaoke.i18n import tr
from karaoke.library.db import SONGS_DIR, Library
from karaoke.lyrics.lrclib import WRITING, keep_copy
from karaoke.lyrics.media import AUDIO_EXT, COMPANION_EXT, MEDIA_EXT, VIDEO_EXT, find_cdg, find_lrc

MAX_ZIP_BYTES = 4 * 1024**3
MAX_ZIP_FILES = 2000
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class ImportReport:
    imported: list[int] = field(default_factory=list)
    attached: list[int] = field(default_factory=list)  # brani già in libreria che hanno ricevuto testo o grafica
    duplicates: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [tr("{} importati", len(self.imported))]
        if self.attached:
            parts.append(tr("{} testi aggiunti", len(self.attached)))
        if self.duplicates:
            parts.append(tr("{} già presenti", len(self.duplicates)))
        if self.skipped:
            parts.append(tr("{} ignorati", len(self.skipped)))
        if self.errors:
            parts.append(tr("{} errori", len(self.errors)))
        return ", ".join(parts)


_NOISE = re.compile(r"\s*[\(\[][^)\]]*(karaoke|instrumental|official|video|lyrics|testo|audio|remaster|hd|4k)[^)\]]*[\)\]]"
                    r"|\s*\|.*$|\b(karaoke( version)?|official (music )?video)\b", re.I)


def parse_name(stem: str) -> tuple[str, str]:
    """'Artista - Titolo' -> (artista, titolo). Toglie un eventuale numero di traccia iniziale."""
    s = stem.replace("_", " ").strip()
    parts = [p.strip() for p in s.split(" - ") if p.strip()]
    if len(parts) >= 2 and parts[0].isdigit():
        parts = parts[1:]
    if len(parts) >= 2:
        return parts[0], " - ".join(parts[1:])
    return "", (parts[0] if parts else s)


def guess_names(video_title: str) -> tuple[str, str]:
    """(artista, titolo) dal nome del video, senza «(Karaoke Version)» e simili. Si controllano prima di scaricare."""
    clean = _NOISE.sub("", video_title).strip(" -–—_:")
    return parse_name(clean.replace(" – ", " - ").replace(" — ", " - ") or video_title)


def _safe_folder_name(label: str) -> str:
    return _BAD_CHARS.sub("", label).strip(" .")[:100].strip(" .") or "brano"


def safe_extract_zip(zip_path: Path, dest: Path) -> list[str]:
    """Estrae solo file multimediali, LRC e CDG; ignora percorsi pericolosi e tutto il resto.
    Ritorna i nomi ignorati."""
    ignored: list[str] = []
    with zipfile.ZipFile(zip_path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise ValueError(tr("ZIP troppo grande"))
        if any(i.flag_bits & 1 for i in infos):
            raise ValueError(tr("ZIP protetto da password"))
        for i in infos:
            parts = PurePosixPath(i.filename.replace("\\", "/")).parts
            ext = PurePosixPath(i.filename).suffix.lower()
            if (not parts or ".." in parts or parts[0] in ("/", "\\") or parts[0][1:2] == ":"
                    or ext not in MEDIA_EXT | COMPANION_EXT):
                ignored.append(i.filename)
                continue
            # nei nomi possono esserci caratteri che Windows non accetta, e «D:» porterebbe su un altro disco
            target = dest.joinpath(*(_BAD_CHARS.sub("", p).strip(" .") or "_" for p in parts))
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    return ignored


def _collect(path: Path, report: ImportReport) -> list[Path]:
    """Elenco dei file da guardare per un percorso dato (cartella o file)."""
    if path.is_dir():
        return [p for p in sorted(path.rglob("*")) if p.is_file()]
    if path.is_file():
        return [path]
    report.errors.append(tr("{}: non trovato", path))
    return []


def _unique_folder(lib: Library, name: str) -> Path:
    base = lib.songs_dir / name
    cand, n = base, 2
    while cand.exists():
        cand = lib.songs_dir / f"{name} ({n})"
        n += 1
    return cand


def import_paths(lib: Library, paths: list[str | Path],
                 progress: Callable[[int, int, str], None] | None = None,
                 cancelled: Callable[[], bool] | None = None) -> ImportReport:
    report = ImportReport()
    files = [f for p in paths for f in _collect(Path(p), report)]
    todo = [f for f in files if f.suffix.lower() in MEDIA_EXT | {".zip"}]
    todo += [f for f in files if f.suffix.lower() in COMPANION_EXT]  # dopo i brani a cui appartengono
    supported = MEDIA_EXT | COMPANION_EXT | {".zip"}
    report.skipped += [f.name for f in files if f.suffix.lower() not in supported]  # include qualunque eseguibile
    for n, f in enumerate(todo):
        if cancelled and cancelled():
            break
        if progress:
            progress(n, len(todo), f.name)
        _import_file(lib, f, report, cancelled)
    if progress:
        progress(len(todo), len(todo), "")
    return report


def _import_file(lib: Library, f: Path, report: ImportReport, cancelled=None) -> None:
    try:
        if f.suffix.lower() == ".zip":
            _import_zip(lib, f, report, cancelled)
        elif f.suffix.lower() in COMPANION_EXT:
            _attach(lib, f, report)
        else:
            _import_one(lib, f, report)
    except Exception as e:  # un file rotto non ferma gli altri
        report.errors.append(f"{f.name}: {e}")


def _import_zip(lib: Library, path: Path, report: ImportReport, cancelled=None) -> None:
    with tempfile.TemporaryDirectory(prefix="karaoke_imp_", ignore_cleanup_errors=True) as tmp:
        report.skipped += [f"{path.name}: {name}" for name in safe_extract_zip(path, Path(tmp))]
        inner = [p for p in sorted(Path(tmp).rglob("*")) if p.is_file()]
        for f in sorted(inner, key=lambda p: p.suffix.lower() in COMPANION_EXT):
            if cancelled and cancelled():
                break
            _import_file(lib, f, report)


def _attach(lib: Library, f: Path, report: ImportReport) -> None:
    """Un .lrc o .cdg arrivato da solo va al brano con lo stesso nome che è già in libreria."""
    ext = f.suffix.lower()
    song = lib.find(*parse_name(f.stem))
    if (song is None or any(f.with_suffix(e).is_file() for e in MEDIA_EXT)  # non è solo: è entrato col suo brano
            or (ext == ".cdg" and Path(song.media).suffix.lower() not in AUDIO_EXT)):
        return
    dest = lib.media_path(song).with_suffix(ext)
    with WRITING:
        if dest.exists():
            new = f.read_bytes()
            if any(p.read_bytes() == new for p in dest.parent.glob(glob.escape(dest.name) + "*")):
                return  # già importato: quello di adesso è lo stesso, o la sua versione parola per parola
            keep_copy(dest)
        shutil.copyfile(f, dest)
    if ext == ".cdg":
        lib.set_kind(song.id, "cdg")
    report.attached.append(song.id)


def _import_one(lib: Library, media: Path, report: ImportReport) -> None:
    artist, title = parse_name(media.stem)
    label = f"{artist} - {title}" if artist else title
    if lib.find(artist, title):
        report.duplicates.append(label)
        return
    ext = media.suffix.lower()
    lrc = find_lrc(media) if ext in AUDIO_EXT else None
    cdg = find_cdg(media) if ext in AUDIO_EXT else None
    kind = "video" if ext in VIDEO_EXT else ("cdg" if cdg else "audio")

    folder = _unique_folder(lib, _safe_folder_name(label))
    folder.mkdir(parents=True)
    try:
        name = f"{folder.name}{ext}"
        shutil.copy2(media, folder / name)
        if lrc:
            shutil.copy2(lrc, folder / f"{folder.name}.lrc")
        if cdg:
            shutil.copy2(cdg, folder / f"{folder.name}.cdg")
        sid = lib.add_song(title, artist, kind, f"{SONGS_DIR}/{folder.name}", name)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    if sid is None:  # corsa con un altro import
        shutil.rmtree(folder, ignore_errors=True)
        report.duplicates.append(label)
    else:
        report.imported.append(sid)
