"""Forced alignment CTC in puro numpy.

Date le probabilità di un modello CTC per un tratto di audio e le parole
cantate in quel tratto, trova quando ogni parola inizia e finisce
(Viterbi CTC classico).
"""

import unicodedata

import numpy as np


# lettere latine dei kana dove il nome Unicode non dice il suono (pronuncia inglese, quella imparata dal modello)
_KANA = {"si": "shi", "ti": "chi", "tu": "tsu", "hu": "fu", "zi": "ji", "di": "ji", "du": "zu", "wo": "o"}


def latin(c: str) -> str:
    """Un carattere in lettere a-z: coreano e kana come si leggono, «*» (una lettera qualunque) per ideogrammi e altri
    alfabeti, vuoto per tutto il resto."""
    c = unicodedata.normalize("NFKC", c.casefold().replace("\u2019", "'"))
    out = ""
    for x in c:
        name = unicodedata.name(x, "")
        if name.startswith("HANGUL SYLLABLE"):
            out += name.split()[-1].lower()
        elif name.startswith(("HIRAGANA LETTER", "KATAKANA LETTER")):
            s = name.split()[-1].lower()
            if " SMALL " in name:  # きゃ, ファ: solo la vocale; っ non si sente
                s = "" if s == "tu" else s[-1]
            out += _KANA.get(s, s)
        else:
            base = "".join(y for y in unicodedata.normalize("NFKD", x) if not unicodedata.combining(y))
            out += "".join(y for y in base if "a" <= y <= "z" or y == "'") or ("*" if x == "*" or (x.isalpha() and name[:8] != "KATAKANA") else "")
    return out


def normalize(word: str) -> str:
    """Una parola in lettere a-z e apostrofo dritto, minuscola, senza accenti; «*» dove non si sa come si legge."""
    return "".join(map(latin, word)).strip("'")  # apostrofi isolati all'inizio o alla fine


def align(logp: np.ndarray, words: list[str], vocab: dict[str, int], blank: int = 0):
    """Allinea le parole ai fotogrammi con Viterbi CTC.

    logp: (T, V) log-probabilità per fotogramma. Ritorna una voce per parola:
    (primo fotogramma, ultimo fotogramma + 1) oppure None se non allineabile.
    """
    logp = np.asarray(logp, dtype=float)
    if logp.ndim != 2:
        logp = np.zeros((0, 0))
    T, V = logp.shape

    # Normalizza le parole e costruisce la sequenza di caratteri (L).
    spans = []
    chars: list[int] = []
    for w in words:
        idx = [vocab[c] for c in normalize(w) if c in vocab]
        if idx:
            spans.append((len(chars), len(chars) + len(idx)))
            chars.extend(idx)
        else:
            spans.append(None)

    if not words:
        return []
    L = len(chars)
    aarr = np.asarray(chars) if chars else np.zeros(0, dtype=np.int64)

    if L == 0 or T == 0:  # se T è troppo corto nessun percorso arriva in fondo: si vede dopo (isfinite)
        return [None] * len(words)

    S = 2 * L + 1  # stati: pari = blank, dispari 2i+1 = carattere i
    neg = -np.inf

    # Transizione +2: lo stato 2i+1 salta a 2i+3 solo se chars[i] != chars[i+1]
    # (due caratteri uguali richiedono almeno un blank in mezzo).
    skip2 = np.zeros(S, dtype=bool)
    if L >= 2:
        skip2[3::2] = aarr[:-1] != aarr[1:]

    # Ogni stato emette solo il suo simbolo o il blank.
    cols = np.full(S, blank)
    cols[1::2] = aarr

    # Si tiene solo il fotogramma prima: un brano intero (T, S) di probabilità occuperebbe gigabyte.
    prev = np.full(S, neg)
    prev[:2] = logp[0, cols[:2]]
    bp = np.zeros((T, S), dtype=np.int8)  # 0=resta, 1=+1, 2=+2

    for t in range(1, T):
        c0 = prev
        c1 = np.empty(S)
        c1[0] = neg
        c1[1:] = prev[:-1]
        c2 = np.empty(S)
        c2[:2] = neg
        c2[2:] = prev[:-2]
        c2 = np.where(skip2, c2, neg)
        m = np.maximum(np.maximum(c0, c1), c2)
        bp[t] = np.argmax(np.stack((c0, c1, c2)), axis=0)
        prev = m + logp[t, cols]

    # Gli ultimi stati accettati sono l'ultimo carattere o il blank finale.
    last = prev
    s = int(2 * L - 1) if last[2 * L - 1] >= last[2 * L] else int(2 * L)
    if not np.isfinite(last[s]):
        return [None] * len(words)

    # Retrocedi dal migliore stato finale per ricostruire il percorso.
    path = np.empty(T, dtype=np.int32)
    for t in range(T - 1, -1, -1):
        path[t] = s
        s = int(s) - int(bp[t, s])

    # Etichetta di ogni fotogramma: -1 per il blank, il simbolo negli stati dispari.
    sym = np.full(T, -1, dtype=np.int32)
    odd = path % 2 == 1
    sym[odd] = aarr[(path[odd] - 1) // 2]

    # Ogni parola: fotogrammi assegnati ai suoi caratteri (non ai blank).
    result = []
    for sp in spans:
        if sp is None:
            result.append(None)
            continue
        a, b = sp
        in_word = (path >= 2 * a + 1) & (path < 2 * b) & (sym >= 0)
        frames = np.flatnonzero(in_word)
        result.append((int(frames[0]), int(frames[-1]) + 1) if frames.size else None)
    return result


def fill_gaps(spans, start: float, end: float) -> list[tuple[float, float]]:
    """Riempie le parole non trovate (None) dividendo lo spazio libero in parti uguali."""
    n = len(spans)
    if n == 0:
        return []
    res: list[tuple[float, float] | None] = [None] * n
    for i, sp in enumerate(spans):
        if sp is not None:
            t0 = min(max(sp[0], start), end)
            t1 = min(max(sp[1], t0), end)
            res[i] = (t0, t1)

    i = 0
    while i < n:
        if res[i] is not None:
            i += 1
            continue
        j = i
        while j < n and res[j] is None:
            j += 1
        prev_end = res[i - 1][1] if i > 0 else start
        next_start = res[j][0] if j < n else end
        space = max(0.0, next_start - prev_end)
        k = j - i
        for m in range(k):
            a = prev_end + m * space / k
            b = prev_end + (m + 1) * space / k
            res[i + m] = (a, b)
        i = j
    return res  # type: ignore[return-value]
