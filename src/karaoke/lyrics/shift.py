"""Di quanto spostare il testo perché cada sulla voce di questa registrazione.

I tempi di LRCLIB sono di un disco; un video o un'altra edizione cominciano prima o dopo, o hanno pezzi in più. Qui si
guarda quanto ogni riga combacia con la voce in ogni punto del brano e si cerca il percorso migliore per tutto il testo:
lo spostamento può scivolare piano, o saltare dove la registrazione ha un pezzo in più o in meno.
Le righe riconosciute male non contano da sole: seguono le vicine.
"""
from __future__ import annotations

import numpy as np

from karaoke.lyrics.ctc import normalize
from karaoke.lyrics.lrc import Line

FPS = 50           # fotogrammi al secondo del modello
STEP = 5           # fotogrammi fra un punto provato e l'altro (0,1 s)
BEFORE = 15        # la voce può partire un po' prima della riga
MAX_FRAMES = 400   # di ogni riga si ascoltano al massimo 8 s
MIN_LETTERS = 4
MAX_UNKNOWN = 0.7  # quota di lettere «*» oltre la quale la riga non dice niente
BACK = 30.0        # al massimo il testo va anticipato di tanto (s)
DRIFT = 1.0        # quanto costa scivolare di 0,1 s da una riga all'altra
JUMP = 8.0         # quanto costa saltare
SHUFFLES = 40      # prove con le righe mescolate


def _curve(em_all: np.ndarray, best: np.ndarray, starts: np.ndarray, chars: np.ndarray, n: int) -> np.ndarray:
    """Quanto le lettere combaciano con gli n fotogrammi che seguono ogni inizio, rispetto al percorso libero."""
    size = 2 * len(chars) + 1  # stati del percorso CTC: pari = silenzio, dispari = lettera
    cols = np.zeros(size, int)
    cols[1::2] = chars
    skip = np.zeros(size, bool)
    skip[3::2] = chars[1:] != chars[:-1]
    em = em_all[:, cols]
    p = np.full((len(starts), size), -np.inf)
    p[:, :2] = em[starts, :2]
    for t in range(1, n):
        m = p.copy()
        np.maximum(m[:, 1:], p[:, :-1], out=m[:, 1:])
        m[:, 2:] = np.where(skip[2:], np.maximum(m[:, 2:], p[:, :-2]), m[:, 2:])
        p = m + em[starts + t]
    e = (p[:, -2:].max(1) - (best[starts + n] - best[starts])) / np.sqrt(len(chars))
    return np.clip((e - np.median(e)) / (e.std() + 1e-9), -1, 5)


def curves(lines: list[Line], logp: np.ndarray, vocab: dict[str, int], memo: dict | None = None) -> np.ndarray:
    """(righe, decimi di secondo): quanto ogni riga combacia se comincia lì. Zero per le righe che non dicono niente."""
    memo = {} if memo is None else memo
    points = len(logp) // STEP
    em = np.concatenate([logp, np.repeat(logp[-1:], MAX_FRAMES + 100, 0)])
    best = np.concatenate([[0.0], np.cumsum(em.max(1))])
    starts = np.maximum(np.arange(points) * STEP - BEFORE, 0)
    out = np.zeros((len(lines), points))
    for i, ln in enumerate(lines):
        chars = np.array([vocab[c] for w in ln.words for c in normalize(w.text) if c in vocab], int)
        if len(chars) < MIN_LETTERS or np.mean(chars == vocab.get("*", -1)) > MAX_UNKNOWN:
            continue
        end = lines[i + 1].start if i + 1 < len(lines) else ln.end
        n = int(np.ceil((end - ln.start) * 2) * FPS / 2) + 2 * BEFORE  # al mezzo secondo: i testi simili si riusano
        n = min(max(n, 2 * len(chars) + 10), MAX_FRAMES + 2 * BEFORE)
        key = (chars.tobytes(), n)
        if key not in memo:
            memo[key] = _curve(em, best, starts, chars, n)
        out[i] = memo[key]
    return out


def _path(z: np.ndarray, starts: list[float]) -> tuple[float, np.ndarray]:
    """z: (righe, spostamenti ogni 0,1 s). Ritorna il punteggio e lo spostamento scelto per ogni riga."""
    n, size = z.shape
    idx = np.arange(size)
    score, back = z[0].copy(), np.zeros((n, size), int)
    for i in range(1, n):
        best, arg = score.copy(), idx.copy()
        for k in (-3, -2, -1, 1, 2, 3):
            c = np.full(size, -np.inf)
            if k > 0:
                c[k:] = score[:-k]
            else:
                c[:k] = score[-k:]
            c -= DRIFT * abs(k)
            m = c > best
            best[m], arg[m] = c[m], idx[m] - k
        top = np.maximum.accumulate(score)
        where = np.maximum.accumulate(np.where(score == top, idx, 0))
        last = np.minimum(idx + int(round((starts[i] - starts[i - 1]) * 10)), size - 1)  # le righe non si scavalcano
        m = top[last] - JUMP > best
        best[m], arg[m] = top[last][m] - JUMP, where[last][m]
        back[i], score = arg, best + z[i]
    d = int(score.argmax())
    path = [d]
    for i in range(n - 1, 0, -1):
        d = back[i, d]
        path.append(d)
    return float(score.max()), np.array(path[::-1])


def find(lines: list[Line], logp: np.ndarray, vocab: dict[str, int], memo: dict | None = None) -> tuple[list[float], float]:
    """Lo spostamento di ogni riga (s) e quanto c'è da fidarsi: di quante volte il testo vero va meglio delle stesse righe
    in disordine, dette agli stessi tempi. Un testo sbagliato va come le sue righe mescolate."""
    starts = [ln.start for ln in lines]
    k = curves(lines, logp, vocab, memo)
    shifts = np.arange(-BACK, max(BACK, len(logp) / FPS - starts[-1]) + 0.01, 0.1)
    at = np.round((np.array(starts)[:, None] + shifts) * 10).astype(int)
    inside = (at >= 0) & (at < k.shape[1])
    at = np.clip(at, 0, k.shape[1] - 1)

    def place(order):
        return np.where(inside, k[np.asarray(order)[:, None], at], -1.0)
    score, path = _path(place(range(len(lines))), starts)
    rng = np.random.default_rng(0)
    chance = [_path(place(rng.permutation(len(lines))), starts)[0] for _ in range(SHUFFLES)]
    return [float(shifts[d]) for d in path], (score - float(np.mean(chance))) / (float(np.std(chance)) + 1e-9)
