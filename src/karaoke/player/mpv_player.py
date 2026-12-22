"""Lettore basato su libmpv. La DLL si cerca in `vendor/` (o nel PATH)."""
from __future__ import annotations

import os
from pathlib import Path

from karaoke.i18n import tr

VENDOR_DIR = Path(__file__).resolve().parents[3] / "vendor"
_DLL_NAMES = ("libmpv-2.dll", "mpv-2.dll", "mpv-1.dll")


class MpvUnavailable(RuntimeError):
    pass


def libmpv_available() -> bool:
    if any((VENDOR_DIR / n).is_file() for n in _DLL_NAMES):
        return True
    return any((Path(p) / n).is_file() for p in os.environ.get("PATH", "").split(os.pathsep) if p
               for n in _DLL_NAMES)


def _import_mpv():
    if VENDOR_DIR.is_dir():
        os.environ["PATH"] = str(VENDOR_DIR) + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(VENDOR_DIR))
    try:
        import mpv
    except OSError as e:
        raise MpvUnavailable(
            tr("libmpv non trovata. Copia libmpv-2.dll nella cartella 'vendor' del progetto.")) from e
    return mpv


class MpvPlayer:
    def __init__(self, **mpv_options):
        self._opts = mpv_options  # es. ao="null" nei test
        self._mpvmod = _import_mpv()
        self._mpv = None
        self._wid: int | None = None
        self._volume = 80
        self._device = "auto"
        self._pitch = 0
        self._speed = 1.0
        self.failed = ""  # vedi base.Player

    def _alive(self) -> bool:
        return self._mpv is not None and not self._mpv.core_shutdown

    def _ensure(self, wid: int | None):
        if self._alive() and wid == self._wid:
            return
        if self._mpv is not None:
            self._mpv.terminate()
        # hwdec: il video lo decodifica la scheda video quando può, altrimenti il processore
        kw = dict(input_default_bindings=False, input_vo_keyboard=False, osc=False, hwdec="auto-safe",
                  keep_open="yes", idle="yes", load_scripts="no", ytdl="no", sub_auto="no", sid="no", **self._opts)
        if wid:
            kw["wid"] = str(int(wid))
        self._mpv = self._mpvmod.MPV(**kw)
        self._mpv.event_callback("end-file")(self._ended)
        self._wid = wid
        self._mpv["volume"] = self._volume
        self._mpv["audio-device"] = self._device
        self._apply_tempo()

    def _ended(self, ev) -> None:
        """Chiamato da un thread di mpv: un file rovinato finisce subito, senza arrivare a eof-reached."""
        if ev.data.reason == ev.data.ERROR:
            self.failed = "audio" if ev.data.error == self._mpvmod.ErrorCode.AO_INIT_FAILED else "file"

    def load(self, path: str, video: bool, wid: int | None = None) -> None:
        self._ensure(wid if video else None)
        self.failed = ""
        self._mpv["vid"] = "auto" if video else "no"
        self._mpv["pause"] = False
        self._mpv.play(str(path))

    def _get(self, prop, default=0.0):
        if self._mpv is None:
            return default
        try:
            v = getattr(self._mpv, prop.replace("-", "_"))  # le proprietà di runtime non stanno in options/
        except Exception:
            return default
        return default if v is None else v

    def play(self):
        if self._alive(): self._mpv["pause"] = False

    def pause(self):
        if self._alive(): self._mpv["pause"] = True

    def toggle(self):
        if self._alive(): self._mpv["pause"] = not self._get("pause", False)

    def stop(self):
        self.failed = ""
        if self._alive(): self._mpv.command("stop")

    def seek(self, seconds: float):
        if self._alive(): self._mpv.command("seek", seconds, "absolute")

    def position(self) -> float: return float(self._get("time-pos", 0.0))
    def duration(self) -> float: return float(self._get("duration", 0.0))
    def is_playing(self) -> bool: return self._mpv is not None and not self._get("pause", True) \
        and not self._get("idle-active", False)
    def finished(self) -> bool: return bool(self._get("eof-reached", False))

    def set_volume(self, volume: int):
        self._volume = int(volume)
        if self._alive(): self._mpv["volume"] = self._volume

    def audio_devices(self) -> list[tuple[str, str]]:
        if self._mpv is None:
            self._ensure(None)
        return [(d["name"], d["description"]) for d in self._get("audio-device-list", [])]

    def set_audio_device(self, name: str):
        self._device = name
        if self._alive(): self._mpv["audio-device"] = name

    def _apply_tempo(self) -> None:
        """Tonalità (rubberband, senza cambiare la velocità) e velocità (senza cambiare la tonalità)."""
        if not self._alive():
            return
        self._mpv["speed"] = self._speed
        self._mpv["audio-pitch-correction"] = True
        try:
            if self._pitch:
                scale = 2 ** (self._pitch / 12)
                self._mpv.command("af", "set", f"rubberband=pitch-scale={scale:.6f}:channels=apart")
            else:
                self._mpv.command("af", "clr", "")
        except Exception:
            pass

    def set_pitch(self, semitones: int):
        self._pitch = max(-12, min(12, int(semitones)))
        self._apply_tempo()

    def set_speed(self, factor: float):
        self._speed = max(0.5, min(2.0, float(factor)))
        self._apply_tempo()

    def shutdown(self):
        if self._mpv:
            self._mpv.terminate()
            self._mpv = None
