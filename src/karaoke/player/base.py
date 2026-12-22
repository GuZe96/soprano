"""Interfaccia del lettore e un lettore finto per test e prove senza libmpv."""
from __future__ import annotations

from typing import Protocol

from karaoke.i18n import tr


class Player(Protocol):
    failed: str  # "" = tutto bene, "file" = non si può leggere, "audio" = l'uscita audio non si apre

    def load(self, path: str, video: bool, wid: int | None = None) -> None: ...
    def play(self) -> None: ...
    def pause(self) -> None: ...
    def toggle(self) -> None: ...
    def stop(self) -> None: ...
    def seek(self, seconds: float) -> None: ...
    def position(self) -> float: ...
    def duration(self) -> float: ...
    def is_playing(self) -> bool: ...
    def set_volume(self, volume: int) -> None: ...
    def audio_devices(self) -> list[tuple[str, str]]: ...  # (nome, descrizione)
    def set_audio_device(self, name: str) -> None: ...
    def set_pitch(self, semitones: int) -> None: ...
    def set_speed(self, factor: float) -> None: ...
    def finished(self) -> bool: ...
    def shutdown(self) -> None: ...


class FakePlayer:
    """Orologio manuale: il tempo avanza solo con `advance()`."""

    def __init__(self, duration: float = 60.0):
        self._duration = duration
        self._pos = 0.0
        self._playing = False
        self.path: str | None = None
        self.video = False
        self.volume = 100
        self.device = "auto"
        self.pitch = 0
        self.speed = 1.0
        self.failed = ""

    def load(self, path, video, wid=None):
        self.path, self.video, self._pos, self._playing, self.failed = path, video, 0.0, True, ""

    def play(self): self._playing = True
    def pause(self): self._playing = False
    def toggle(self): self._playing = not self._playing
    def stop(self): self._playing, self._pos, self.failed = False, 0.0, ""
    def seek(self, seconds): self._pos = min(max(seconds, 0.0), self._duration)
    def position(self): return self._pos
    def duration(self): return self._duration
    def is_playing(self): return self._playing
    def set_volume(self, volume): self.volume = volume
    def audio_devices(self): return [("auto", tr("Predefinito"))]
    def set_audio_device(self, name): self.device = name
    def set_pitch(self, semitones): self.pitch = int(semitones)
    def set_speed(self, factor): self.speed = float(factor)
    def finished(self): return self._pos >= self._duration
    def shutdown(self): pass

    def advance(self, seconds: float) -> None:
        if self._playing:
            self._pos = min(self._pos + seconds * self.speed, self._duration)
