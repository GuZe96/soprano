"""Elenco dispositivi audio (WASAPI) e prova audio."""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import sounddevice as sd


@dataclass(frozen=True)
class DeviceInfo:
    index: int
    name: str
    max_input: int
    max_output: int
    sample_rate: float


def _wasapi_index() -> int | None:
    for i, api in enumerate(sd.query_hostapis()):
        if "WASAPI" in api["name"]:
            return i
    return None


def list_devices() -> list[DeviceInfo]:
    wasapi = _wasapi_index()
    out = []
    for i, d in enumerate(sd.query_devices()):
        if wasapi is not None and d["hostapi"] != wasapi:
            continue
        out.append(DeviceInfo(i, d["name"], d["max_input_channels"], d["max_output_channels"],
                              d["default_samplerate"]))
    return out


def input_devices() -> list[DeviceInfo]:
    return [d for d in list_devices() if d.max_input > 0]


def output_devices() -> list[DeviceInfo]:
    return [d for d in list_devices() if d.max_output > 0]


def by_name(devs: list[DeviceInfo]) -> dict[str, DeviceInfo]:
    """Per nome, perché il numero cambia quando si collega qualcosa; due apparecchi con lo stesso nome restano distinti."""
    out: dict[str, DeviceInfo] = {}
    for d in devs:
        name, n = d.name, 2
        while name in out:
            name, n = f"{d.name} #{n}", n + 1
        out[name] = d
    return out


def mic_inputs(devs: list[DeviceInfo]) -> dict[str, tuple[int, int]]:
    """Ogni canale di ogni ingresso è un microfono possibile: nome -> (apparecchio, canale)."""
    return {name if d.max_input == 1 else f"{name} · ch {ch + 1}": (d.index, ch)
            for name, d in by_name(devs).items() for ch in range(d.max_input)}


def same_cable(mic: str, out: str | None) -> bool:
    """Un cavo virtuale (VB-CABLE e simili) scelto sia come microfono sia come uscita è un anello: il suono gira sempre più forte."""
    def cable(name: str) -> str:
        return re.sub(r"\b(in 16ch|input|output) | · ch \d+$| #\d+$", "", name.lower())
    return bool(out) and "cable" in cable(out) and cable(mic) == cable(out)


def is_virtual(name: str) -> bool:
    """Ingressi che ripetono il suono del PC invece di ascoltare una voce."""
    return bool(re.search(r"cable|virtual|voicemeeter|stereo mix|missaggio stereo|what u hear", name, re.I))


class Listener:
    """«Parlaci dentro»: per qualche secondo ascolta gli ingressi e dice in quale c'è una voce. Non esce nessun suono."""
    VOICE = 0.06  # picco da voce vicina al microfono; chi parla dall'altra parte della stanza resta sotto

    def __init__(self, inputs: dict[str, tuple[int, int]]):
        """inputs: nome -> (apparecchio, canale), come mic_inputs()."""
        self.inputs = inputs
        self.peaks: dict[int, np.ndarray] = {}
        self._streams: list = []

    def start(self) -> None:
        for dev in dict.fromkeys(d for d, _ in self.inputs.values()):
            try:
                info = sd.query_devices(dev)
                s = sd.InputStream(samplerate=int(info["default_samplerate"]), device=dev, channels=info["max_input_channels"],
                                   dtype="float32", callback=lambda data, _n, _t, _s, d=dev: self.hear(d, data))
                s.start()
                self._streams.append(s)
            except Exception:  # un ingresso occupato non ferma gli altri
                continue

    def hear(self, dev: int, block: np.ndarray) -> None:
        self.peaks[dev] = np.maximum(self.peaks.get(dev, 0.0), np.abs(block).max(axis=0))

    def best(self) -> str | None:
        """Il più forte, se è una voce: la stessa voce arriva piano anche negli altri microfoni."""
        loud = {name: float(self.peaks[d][ch]) for name, (d, ch) in self.inputs.items() if d in self.peaks and ch < len(self.peaks[d])}
        name = max(loud, key=loud.get, default=None)
        return name if name and loud[name] >= self.VOICE else None

    def stop(self) -> None:
        for s in self._streams:
            s.stop()
            s.close()
        self._streams = []


def make_test_tone(sample_rate: int, seconds: float = 1.0, freq: float = 440.0) -> np.ndarray:
    t = np.arange(int(sample_rate * seconds)) / sample_rate
    tone = 0.2 * np.sin(2 * np.pi * freq * t)
    fade = np.minimum(1.0, np.minimum(t, seconds - t) / 0.05)
    return (tone * fade).astype(np.float32)


def play_test_tone(device: int | None) -> None:
    """Suona un breve La (non bloccante)."""
    info = sd.query_devices(device, "output")
    sr = int(info["default_samplerate"])
    mono = make_test_tone(sr)
    chans = min(2, info["max_output_channels"]) or 1
    sd.play(np.repeat(mono[:, None], chans, axis=1), sr, device=device)
