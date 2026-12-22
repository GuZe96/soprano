"""Mette a tempo i testi che hanno solo i tempi di riga (quelli di LRCLIB): prima tutto il testo sulla voce, perché i tempi
sono spesso di un'altra registrazione (shift.py), poi parola per parola dove la voce si riconosce (word_timing.py).

Un piccolo modello (ONNX, solo processore) ascolta il brano così com'è: nessuna separazione di voce e base.
Il modello (licenza CC-BY-NC-4.0, uso non commerciale) non è nel programma: si scarica la prima volta che serve.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from statistics import median
from typing import Callable

import numpy as np

from karaoke import deps
from karaoke.downloads.ytdlp_backend import DownloadError
from karaoke.i18n import tr
from karaoke.lyrics import shift, word_timing
from karaoke.lyrics.editor_model import shift_all, shift_each, to_lrc
from karaoke.lyrics.lrc import Line, Word, parse_lrc

URL = ("https://huggingface.co/onnx-community/mms-300m-1130-forced-aligner-ONNX/resolve/"
       "2100fb247d8e43962eef24491597fbeb8b469531/onnx/model_q4f16.onnx")
SHA256 = "d02ba7644216c7ecf9c0189c5ee8fbebccf58e25246e69cf20e2ba21356c75ad"
SIZE = 196703176
MIN_SURE = 4.0  # sotto questa sicurezza (shift.find) il testo non si tocca: quelli di altre canzoni arrivano a 2,5
NEAR, MIN_NEAR = 9, 3  # righe riconosciute più vicine da cui prendere gli ultimi decimi, e quante ne servono
SAME = 1.0  # solo fra righe spostate della stessa quantità: oltre un salto la registrazione è un'altra (s)
VOCAB = {c: i for i, c in enumerate("aienoutsrmkldghybpwcvjzf'qx*", 4)}  # «*» = una lettera qualunque, colonna aggiunta


def model_path() -> Path:
    return deps.bin_dir() / "allineatore.onnx"


def _samples(media: Path) -> np.ndarray:
    exe = deps.tool("ffmpeg")
    if not exe:
        raise DownloadError(tr("FFmpeg non trovato: serve per unire audio e video."))
    r = subprocess.run([exe, "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", str(word_timing.SR), "-f", "f32le", "-"],
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return np.frombuffer(r.stdout[:len(r.stdout) // 4 * 4], np.float32)


class Aligner:
    """Ascolta il brano e ritorna il testo a tempo ("" se non si è sicuri), righe con i tempi delle parole e righe totali."""

    def retime(self, media: Path, text: str, others: Callable[[], list[str]], step: Callable[[str], None],
               stopped: Callable[[], bool]) -> tuple[str, int, int]:
        """others: altri testi della stessa canzone, chiesti solo se quello in uso non combacia con la voce."""
        path = model_path()
        if not path.is_file():
            def progress(done: int) -> None:
                step(tr("Scarico il modello per i tempi delle parole: {}% (solo la prima volta)", 100 * done // SIZE))
            try:
                deps.download(URL, path, SHA256, progress, stopped)
            except deps.DepsError as e:
                raise DownloadError(str(e)) from e
        import onnxruntime as ort
        step(tr("Sincronizzo il testo parola per parola…"))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1  # 53 s a brano invece di 30, ma un core invece di quattro: gira mentre si usa il programma
        opts.enable_cpu_mem_arena = False  # 850 MB invece di 1300
        session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])

        def run(x: np.ndarray) -> np.ndarray:
            if stopped():
                raise deps.Stopped()
            return session.run(None, {"input_values": x})[0]
        logp = word_timing.log_probs(_samples(media), run)
        if not len(logp):
            return "", 0, 1
        logp = np.concatenate([logp, logp[:, 4:31].max(1, keepdims=True)], 1)
        memo: dict = {}  # le righe uguali di testi diversi si ascoltano una volta sola
        lines, sure = self._place(text, logp, memo)
        if sure < MIN_SURE:
            for other in others():
                if stopped():
                    raise deps.Stopped()
                new = self._place(other, logp, memo)
                if new[1] > sure:
                    lines, sure = new
        if sure < MIN_SURE:
            return "", 0, max(len(lines), 1)
        timed, good = word_timing.time_lines(lines, logp, VOCAB)
        return to_lrc(timed), good, len(lines)

    @staticmethod
    def _place(text: str, logp: np.ndarray, memo: dict) -> tuple[list[Line], float]:
        """Tutte le righe spostate sulla voce, e quanto c'è da fidarsi."""
        lines = parse_lrc(text).lines
        if not lines:
            return [], 0.0
        by, sure = shift.find(lines, logp, VOCAB, memo)
        moved = _move(lines, by)
        if sure >= MIN_SURE:  # le righe riconosciute dicono gli ultimi decimi anche alle vicine
            heard = word_timing.time_lines(moved, logp, VOCAB)[0]
            late = [(i, b.start - a.start) for i, (a, b) in enumerate(zip(moved, heard)) if a is not b]
            for i in range(len(lines)):
                near = sorted((abs(j - i), d) for j, d in late if abs(by[j] - by[i]) < SAME)[:NEAR]
                if len(near) >= MIN_NEAR:
                    moved[i] = shift_all([moved[i]], median(d for _, d in near))[0]
            moved = _move(moved, [0.0] * len(moved))
        return moved, sure


def _move(lines: list[Line], by: list[float]) -> list[Line]:
    out = shift_each(lines, by)
    return [_squeeze(a, b.start) if b and a.end > b.start > a.start else a for a, b in zip(out, [*out[1:], None])]


def _squeeze(ln: Line, end: float) -> Line:
    """Dove la registrazione ha un pezzo in meno una riga finirebbe oltre l'inizio della prossima: le parole si stringono."""
    def at(t: float) -> float:
        return ln.start + (t - ln.start) * (end - ln.start) / (ln.end - ln.start)
    return Line(ln.start, end, tuple(Word(at(w.start), at(w.end), w.text, tuple((at(t), f) for t, f in w.steps))
                                     for w in ln.words), ln.voice)
