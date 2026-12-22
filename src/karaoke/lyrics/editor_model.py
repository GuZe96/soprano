"""Modifica dei tempi di un testo LRC: sposta una riga o tutte, cambia il testo, riscrive il file (formato a parole)."""
from __future__ import annotations

from karaoke.lyrics.lrc import VOICE_TAGS, Line, Word, _plain_words, parse_lrc


def load_lines(lrc_text: str) -> list[Line]:
    return list(parse_lrc(lrc_text).lines)


def _shift(line: Line, delta: float) -> Line:
    return Line(max(line.start + delta, 0.0), max(line.end + delta, 0.0),
                tuple(Word(max(w.start + delta, 0.0), max(w.end + delta, 0.0), w.text,
                           tuple((max(t + delta, 0.0), f) for t, f in w.steps)) for w in line.words), line.voice)


def shift_all(lines: list[Line], delta: float) -> list[Line]:
    return [_shift(ln, delta) for ln in lines]


def shift_each(lines: list[Line], deltas: list[float]) -> list[Line]:
    return [_shift(ln, d) for ln, d in zip(lines, deltas)]


def shift_from(lines: list[Line], index: int, delta: float) -> list[Line]:
    """Sposta la riga `index` e tutte le successive (utile quando il testo è in ritardo solo da un certo punto)."""
    return lines[:index] + [_shift(ln, delta) for ln in lines[index:]]


def set_start(lines: list[Line], index: int, start: float) -> list[Line]:
    """Porta l'inizio della riga a `start` spostando anche le sue parole."""
    out = list(lines)
    out[index] = _shift(out[index], start - out[index].start)
    return out


def set_text(lines: list[Line], index: int, text: str) -> list[Line]:
    ln = lines[index]
    words = _plain_words(text, ln.start, ln.end)
    out = list(lines)
    out[index] = Line(ln.start, ln.end, tuple(words), ln.voice) if words else ln
    return out


def delete_line(lines: list[Line], index: int) -> list[Line]:
    return lines[:index] + lines[index + 1:]


def _stamp(t: float) -> str:
    t = max(t, 0.0)
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def _word(w: Word) -> str:
    """Parola con un tempo per sillaba: «<00:01.00>vo<00:01.40>lare»."""
    out, last = f"<{_stamp(w.start)}>", 0
    for t, f in w.steps:
        cut = round(f * len(w.text))
        if last < cut < len(w.text):
            out += f"{w.text[last:cut]}<{_stamp(t)}>"
            last = cut
    return out + w.text[last:]


def to_lrc(lines: list[Line]) -> str:
    out = []
    for ln in sorted(lines, key=lambda x: x.start):
        if not ln.words:
            continue
        body = ""
        for w, nxt in zip(ln.words, ln.words[1:]):
            pause = f"<{_stamp(w.end)}>" if nxt.start - w.end > 0.05 else ""  # la voce si ferma: il colore anche
            body += f"{_word(w)}{pause} "
        body += _word(ln.words[-1])
        tag = f"{VOICE_TAGS[ln.voice]}: " if ln.voice in VOICE_TAGS else ""
        out.append(f"[{_stamp(ln.start)}]{tag}{body}<{_stamp(ln.words[-1].end)}>")
    return "\n".join(out) + "\n"
