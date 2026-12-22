"""Microfoni (fino a 4, anche su apparecchi diversi) -> effetti -> somma -> uscita."""
from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
import sounddevice as sd
from pedalboard import Limiter

from .effects import MicProcessor

from karaoke.i18n import tr

MAX_MICS = 4


@dataclass
class Mic:
    device: int
    channel: int = 0
    volume: float = 1.0  # si moltiplica per il volume generale
    muted: bool = False


class DriftBuffer:
    """Riserva tra un microfono e l'uscita quando sono apparecchi diversi: i loro orologi non vanno mai uguali, quindi si
    legge un campione in più o in meno per blocco (non si sente) per tenere la riserva intorno a `target`.
    Parte da 15 ms e cresce fino a 40 solo se quel microfono consegna il suono a scatti."""

    def __init__(self, channels: int, sample_rate: int):
        self.target, self.limit = int(sample_rate * 0.015), int(sample_rate * 0.1)
        self.max_target = int(sample_rate * 0.04)
        self._buf = np.zeros((0, channels), np.float32)
        self._lock = threading.Lock()
        self._ready, self._avg = False, 0.0

    def write(self, block: np.ndarray) -> None:
        with self._lock:
            self._buf = np.concatenate([self._buf, block])
            if len(self._buf) > self.limit:  # uscita ferma per un po': si riparte dal suono più recente
                self._buf, self._ready = self._buf[-self.target:], False

    def read(self, n: int) -> np.ndarray:
        with self._lock:
            silence = np.zeros((n, self._buf.shape[1]), np.float32)
            if not self._ready:
                if len(self._buf) < n + self.target:
                    return silence
                self._buf, self._ready, self._avg = self._buf[-(n + self.target):], True, self.target
            take = n + (self._avg > self.target * 1.5) - (self._avg < self.target * 0.5 and n > 1)
            if len(self._buf) < take:
                self._ready = False
                self.target = min(self.target * 4 // 3, self.max_target)
                return silence
            if self._avg > self.target * 3:  # troppo ritardo accumulato: meglio un piccolo salto che un'eco lunga
                self._buf, self._avg = self._buf[-(take + self.target):], self.target
            out, self._buf = self._buf[:take], self._buf[take:]
            self._avg += 0.02 * (len(self._buf) - self._avg)
        if take != n:
            at = np.linspace(0, take - 1, n)
            out = np.stack([np.interp(at, np.arange(take), c) for c in out.T], axis=1).astype(np.float32)
        return out


class MicEngine:
    def __init__(self, mics: list[Mic], output_device: int, sample_rate: int | None = None, out_channels: int = 2,
                 volume: float = 0.6, reverb: float = 0.25, muted: bool = False,
                 gate: float = 0.0, feedback: bool = False):
        if not 1 <= len(mics) <= MAX_MICS:
            raise ValueError(tr("da 1 a {} ingressi", MAX_MICS))
        self.mics = list(mics)
        self.output_device = output_device
        self.out_channels = out_channels
        self.sample_rate = sample_rate or int(sd.query_devices(output_device)["default_samplerate"])
        self.volume, self.muted = volume, muted
        self.processors = [MicProcessor(self.sample_rate, volume * m.volume, reverb, muted or m.muted, gate, feedback)
                           for m in self.mics]
        self._limiter = Limiter(threshold_db=-3.0, release_ms=100.0)  # sulla somma: più voci insieme non distorcono
        self.levels = [0.0] * len(self.mics)  # quanto è forte adesso ogni microfono, dopo volume e muto (0-1)
        self.failed: set[int] = set()  # apparecchi che non si sono aperti
        self._buffers: dict[int, DriftBuffer] = {}
        self._streams: list = []

    # --- controlli generali ---
    def set_volume(self, v: float) -> None:
        self.volume = v
        self._levels()

    def set_muted(self, m: bool) -> None:
        self.muted = m
        self._levels()

    def set_reverb(self, v: float) -> None:
        for p in self.processors:
            p.set_reverb(v)

    def set_gate(self, v: float) -> None:
        for p in self.processors:
            p.set_gate(v)

    def set_feedback(self, on: bool) -> None:
        for p in self.processors:
            p.set_feedback(on)

    # --- un microfono ---
    def set_mic(self, i: int, volume: float, muted: bool) -> None:
        self.mics[i].volume, self.mics[i].muted = volume, muted
        self._levels()

    def _levels(self) -> None:
        for m, p in zip(self.mics, self.processors):
            p.set_volume(self.volume * m.volume)
            p.set_muted(self.muted or m.muted)

    # --- elaborazione (testabile senza dispositivi) ---
    def process_block(self, blocks: dict[int, np.ndarray], outdata: np.ndarray) -> None:
        """blocks: per ogni apparecchio, i suoi canali (frame, canali)."""
        mix = np.zeros((len(outdata), 1), np.float32)
        fall = 0.5 ** (len(outdata) / self.sample_rate / 0.1)  # la lancetta scende a metà ogni decimo di secondo
        for i, (m, proc) in enumerate(zip(self.mics, self.processors)):
            block = blocks.get(m.device)
            if block is not None and m.channel < block.shape[1]:
                out = proc.process(block[:, m.channel:m.channel + 1])
                mix += out
                self.levels[i] = max(float(np.abs(out).max(initial=0.0)), self.levels[i] * fall)
        if len(self.mics) > 1:
            mix = np.clip(self._limiter(mix.T, self.sample_rate, reset=False).T, -1.0, 1.0)
        outdata[:] = mix  # uguale su tutti i canali di uscita

    # --- flussi ---
    def start(self) -> None:
        """Il primo apparecchio che si apre lavora insieme all'uscita (ritardo minimo), gli altri passano da una riserva."""
        if self._streams:
            return
        self.failed, self._buffers = set(), {}
        error = None
        for dev in dict.fromkeys(m.device for m in self.mics):
            stream = None
            try:
                stream = self._open_input(dev) if self._streams else self._open_main(dev)
                stream.start()
                self._streams.append(stream)
            except Exception as e:
                error = e
                self.failed.add(dev)
                self._buffers.pop(dev, None)
                if stream is not None:
                    stream.close()
        if not self._streams:
            raise error

    def _input_args(self, dev: int) -> tuple[int, object]:
        """Tutti i canali (WASAPI condiviso non ne apre una parte) e conversione se la frequenza non è quella dell'uscita."""
        info = sd.query_devices(dev)
        convert = int(info["default_samplerate"]) != self.sample_rate
        return info["max_input_channels"], sd.WasapiSettings(auto_convert=True) if convert else None

    def _open_main(self, dev: int):
        channels, extra = self._input_args(dev)

        def callback(indata, outdata, frames, time, status):  # pragma: no cover - audio thread
            self.process_block({dev: indata, **{d: b.read(frames) for d, b in list(self._buffers.items())}}, outdata)
        return sd.Stream(samplerate=self.sample_rate, blocksize=0, latency="low", device=(dev, self.output_device),
                         channels=(channels, self.out_channels), dtype="float32", extra_settings=(extra, None),
                         callback=callback)

    def _open_input(self, dev: int):
        channels, extra = self._input_args(dev)
        buf = DriftBuffer(channels, self.sample_rate)
        stream = sd.InputStream(samplerate=self.sample_rate, blocksize=0, latency="low", device=dev, channels=channels,
                                dtype="float32", extra_settings=extra,
                                callback=lambda indata, frames, time, status: buf.write(indata))
        self._buffers[dev] = buf
        return stream

    def stop(self) -> None:
        for s in self._streams:
            s.stop()
            s.close()
        self._streams = []

    @property
    def running(self) -> bool:
        return bool(self._streams)

    @property
    def lost(self) -> bool:
        """Un apparecchio si è fermato da solo (scollegato)."""
        return any(not s.active for s in self._streams)
