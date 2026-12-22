"""Riconoscimento del tipo di file e ricerca di testo (LRC) o grafica (CDG) abbinati."""
from __future__ import annotations

import subprocess
from enum import Enum
from pathlib import Path

VIDEO_EXT = {".mp4", ".mkv", ".webm"}
AUDIO_EXT = {".mp3", ".m4a", ".flac", ".wav"}
MEDIA_EXT = VIDEO_EXT | AUDIO_EXT
COMPANION_EXT = {".lrc", ".cdg"}


class MediaKind(Enum):
    VIDEO = "video"  # karaoke già pronto (testo nel video)
    AUDIO = "audio"  # audio + LRC
    CDG = "cdg"  # audio + grafica CD+G


def _sibling(path: Path, ext: str) -> Path | None:
    for cand in (path.with_suffix(ext), path.with_suffix(ext.upper())):
        if cand.is_file():
            return cand
    return None


def find_lrc(path: str | Path) -> Path | None:
    return _sibling(Path(path), ".lrc")


def find_cdg(path: str | Path) -> Path | None:
    return _sibling(Path(path), ".cdg")


def classify(path: str | Path) -> MediaKind | None:
    p = Path(path)
    ext = p.suffix.lower()
    if ext in VIDEO_EXT:
        return MediaKind.VIDEO
    if ext in AUDIO_EXT:
        return MediaKind.CDG if find_cdg(p) else MediaKind.AUDIO
    return None


def duration(path: str | Path) -> float:
    """Durata in secondi letta con ffprobe (0 se non si riesce)."""
    from karaoke import deps
    exe = deps.tool("ffprobe")
    if not exe:
        return 0.0
    try:
        r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        return float(r.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def read_text_guess(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):  # «Unicode» del Blocco note
        return raw.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")
