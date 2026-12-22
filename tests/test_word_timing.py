"""Test dei tempi per parola (word_timing), con logp sintetici: niente rete, niente modello."""
import numpy as np
import pytest

from karaoke.lyrics.lrc import Line, Word
from karaoke.lyrics.word_timing import FPS, HOP, LATE, SR, log_probs, time_lines

V = 10            # vocabolario: 0 = blank, 1..9 = lettere a..i
BLANK = 0
A, B, C, D, E, F, G, H, I = 1, 2, 3, 4, 5, 6, 7, 8, 9  # lettere di prova
VOCAB = {c: i + 1 for i, c in enumerate("abcdefghi")}


def synth(frames, T, v=V):
    """logp (T, v) sintetico: ~0 sul simbolo giusto e -15 sugli altri.

    frames: lista di (primo_fotogramma, simbolo); ogni simbolo dura 4 fotogrammi.
    Nei fotogrammi delle parole il blank è -15 (altrimenti i percorsi CTC a pari
    punteggio renderebbero l'allineamento arbitrario); negli altri il blank vale 0.
    """
    logp = np.full((T, v), -15.0)
    logp[:, BLANK] = 0.0
    for f, ch in frames:
        for k in range(4):  # ogni simbolo resta nei 4 fotogrammi della parola
            if 0 <= f + k < T:
                logp[f + k, ch] = 0.0
                logp[f + k, BLANK] = -15.0
    return logp


def line_of(words, start=0.0, end=None, voice=0):
    ws = tuple(Word(s, s + 0.3, t) for s, t in words)
    e = end if end is not None else (ws[-1].end if ws else start)
    return Line(start, e, ws, voice)


def test_words_at_right_times():
    # "ab" (frame 20), "cd" (frame 40), "ef" (frame 56): l'inizio di ogni parola
    # è l'inizio della sua parola nel logp, meno LATE (tolleranza 0.03)
    logp = synth([(20, A), (24, B), (40, C), (44, D), (56, E), (58, F)], 70)
    ln = line_of([(0.0, "ab"), (0.4, "cd"), (0.8, "ef")])
    out, n = time_lines([ln], logp, VOCAB)
    assert n == 1
    w = out[0].words
    assert w[0].start == pytest.approx(20 / FPS - LATE, abs=0.03)
    assert w[1].start == pytest.approx(40 / FPS - LATE, abs=0.03)
    assert w[2].start == pytest.approx(56 / FPS - LATE, abs=0.03)
    assert w[0].end == pytest.approx(w[1].start)  # fine = inizio della parola dopo
    assert out[0].start == w[0].start  # line.start = inizio della prima parola


def test_long_pause_respected():
    # "ab" e "cd" subito, poi "efgh" dopo una pausa lunga: la pausa resta
    logp = synth([(20, A), (24, B), (28, C), (32, D), (50, E), (54, F), (58, G), (62, H)], 70)
    ln = line_of([(0.0, "ab"), (0.4, "cd"), (1.0, "efgh")])
    out, n = time_lines([ln], logp, VOCAB)
    assert n == 1
    w = out[0].words
    assert w[2].start == pytest.approx(50 / FPS - LATE, abs=0.03)
    assert w[2].start - w[0].start > 0.2  # la pausa fra il primo gruppo e "efgh" resta


def test_uniform_noise_gives_original():
    logp = np.full((100, V), -np.log(V))
    ln = line_of([(0.0, "abcd")])
    out, n = time_lines([ln], logp, VOCAB)
    assert n == 0
    assert out[0] is ln


def test_japanese_line_unchanged():
    logp = synth([], 100)
    ln = line_of([(0.0, "こんにちは")])
    out, n = time_lines([ln], logp, VOCAB)
    assert n == 0
    assert out[0] is ln


def test_one_non_latin_word_between_two():
    # "abc" e "def" allineate, "日本語" no: quella in mezzo sta fra le due
    logp = synth([(20, A), (24, B), (28, C), (40, D), (44, E), (48, F)], 60)
    ln = line_of([(0.0, "abc"), (0.4, "日本語"), (1.0, "def")])
    out, n = time_lines([ln], logp, VOCAB)
    assert n == 1
    w = out[0].words
    assert w[0].start < w[1].start <= w[2].start


def test_voice_and_order_kept():
    # righe con lettere distinte: entrambe allineate, voice conservata e inizi crescenti
    logp = synth([(10, A), (14, B), (18, C), (22, D), (26, E), (30, F),
                  (60, G), (64, H), (68, I), (72, G), (76, H), (80, I)], 130)
    l1 = line_of([(0.0, "abcdef")], start=0.0, voice=1)
    l2 = line_of([(0.0, "ghighi")], start=0.8, voice=2)
    out, n = time_lines([l1, l2], logp, VOCAB)
    assert [ln.voice for ln in out] == [1, 2]
    assert out[0].start <= out[1].start


def test_empty_list():
    out, n = time_lines([], np.zeros((10, V)), VOCAB)
    assert out == [] and n == 0


def _fake_run_factory():
    """run che per ogni fotogramma emette il logit del simbolo della posizione globale."""
    state = {"i": 0}

    def fake_run(x):
        steps = x.shape[1] // HOP
        logits = np.zeros((1, steps, V))
        for k in range(steps):
            logits[0, k, (state["i"] + k) % V] = 1000.0
        state["i"] += steps
        return logits

    return fake_run


def test_log_probs_length_and_sums_to_one():
    T = 47 * SR
    samples = np.zeros(T, dtype=np.float32)
    lp = log_probs(samples, _fake_run_factory())
    assert lp.shape[0] == T // HOP
    sums = np.exp(lp).sum(axis=1)
    assert np.allclose(sums, 1.0)


def test_log_probs_no_gaps_between_windows():
    # il simbolo emesso segue la posizione globale: nessun buco né doppione fra le finestre
    T = 47 * SR
    samples = np.zeros(T, dtype=np.float32)
    lp = log_probs(samples, _fake_run_factory())
    vals = np.argmax(lp, axis=1)
    expected = np.arange(T // HOP) % V
    assert np.array_equal(vals, expected)


# --- pause, sillabe e testi di un'altra registrazione
ABC = {c: i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz", 1)}


def sung(words, total):
    """logp di un canto: words = [(parola, inizio, secondi fra una lettera e l'altra)]."""
    m = np.full((int(total * 50), 27), -15.0)
    m[:, 0] = 0.0
    for text, t, gap in words:
        for k, c in enumerate(text):
            f = round((t + k * gap) * 50)
            m[f] = -15.0
            m[f, ABC[c]] = 0.0
    return m


def lines_at(*rows):
    from karaoke.lyrics.lrc import parse_lrc
    return parse_lrc("\n".join(f"[{int(t // 60):02d}:{t % 60:05.2f}]{text}" for t, text in rows)).lines


def test_color_stops_with_the_voice_and_follows_syllables():
    from karaoke.lyrics.word_timing import time_lines
    logp = sung([("altri", 1.0, 0.1), ("giorni", 6.0, 0.5)], 12)
    (ln, _), good = time_lines(lines_at((1.0, "altri giorni"), (10.0, "x")), logp, ABC)
    assert good == 1
    first, second = ln.words
    assert first.end < 2.0 and second.start == pytest.approx(6.0, abs=0.06)  # cinque secondi di pausa, colore fermo
    assert second.fill(7.0) == pytest.approx(2 / 6, abs=0.08)  # «gi» cantate, la «o» comincia adesso


TEXT = ["luna piena stasera", "vento dal mare", "cammino piano piano", "torna presto amore", "dormi ancora un poco",
        "canta la mia voce", "sopra i tetti rossi", "passa un treno lento", "nessuno guarda fuori", "resta con me domani",
        "balla fino a tardi", "chiudi quella porta"]


def heard(starts):
    return sung([(w, t + k * 0.9, 0.1) for t, row in zip(starts, TEXT) for k, w in enumerate(row.split())], max(starts) + 12)


def placed(monkeypatch, rows, real):
    from karaoke.lyrics import aligner
    monkeypatch.setattr(aligner, "VOCAB", ABC)
    return aligner.Aligner._place("\n".join(f"[{int(t // 60):02d}:{t % 60:05.2f}]{text}" for t, text in rows), heard(real), {})


def test_lyrics_of_another_recording_are_moved_onto_the_voice(monkeypatch):
    real = [5 + 5 * k + 3 * (k > 5) for k in range(12)]  # dopo la sesta riga questa registrazione ha 3 secondi in più
    lines, sure = placed(monkeypatch, [(25 + 5 * k, row) for k, row in enumerate(TEXT)], real)
    assert [ln.start for ln in lines] == pytest.approx(real, abs=0.1) and sure > 4


def test_a_line_that_cannot_be_heard_follows_the_others(monkeypatch):
    real = [5, 10, 15, 20, 25, 30]
    rows = [(t + 2, "愛" if k == 3 else row) for k, (t, row) in enumerate(zip(real, TEXT))]
    assert [ln.start for ln in placed(monkeypatch, rows, real)[0]] == pytest.approx(real, abs=0.1)


def test_unrelated_lyrics_are_not_trusted():
    from karaoke.lyrics.aligner import MIN_SURE
    from karaoke.lyrics.shift import find
    rows = ["sole nero alto", "mare calmo blu", "strada lunga vuota", "treno lento notte", "pioggia sui vetri", "mani fredde ancora"]
    assert find(lines_at(*[(5 * k + 1, row) for k, row in enumerate(rows)]), heard([5, 10, 15, 20, 25, 30]), ABC)[1] < MIN_SURE


def test_one_character_can_be_many_letters():
    from karaoke.lyrics.word_timing import _steps
    # 사랑 = sa-rang: il colore passa al secondo segno quando comincia la «r»
    assert _steps("사랑", 0.0, 2.0, [0.0, 0.2, 1.0, 1.2, 1.4, 1.6]) == ((1.0, 0.5),)
