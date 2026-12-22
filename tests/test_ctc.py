import numpy as np
import pytest

from karaoke.lyrics.ctc import align, fill_gaps, normalize

VOCAB = {"s": 1, "o": 2, "l": 3, "e": 4, "u": 5, "n": 6, "a": 7, "p": 8}
V = 9
BLANK = 0


def make_logp(seq):
    """Matrice sintetica: il simbolo atteso ha log-prob 0, gli altri -13.8."""
    m = np.full((len(seq), V), -13.8)
    for t, sym in enumerate(seq):
        m[t, sym] = 0.0
    return m


def test_normalize():
    assert normalize("Città!") == "citta"
    assert normalize("PERCHÉ") == "perche"
    assert normalize("l\u2019amore") == "l'amore"
    assert normalize("'ciao'") == "ciao"
    assert normalize("123") == ""
    assert normalize("사랑해") == "saranghae" and normalize("アイドル") == "aidoru"
    assert normalize("愛") == "*" and normalize("любовь") == "******"  # si sente una lettera, non si sa quale
    assert normalize("") == ""


def test_align_base():
    # sole luna: blank iniziale, blank fra i caratteri e fra le parole
    seq = [0, 1, 0, 2, 0, 3, 0, 4, 0, 0, 3, 0, 5, 0, 6, 0, 7, 0]
    res = align(make_logp(seq), ["sole", "luna"], VOCAB)
    assert res == [(1, 8), (10, 17)]


def test_align_lettera_doppia():
    # palla: la doppia l richiede un blank in mezzo
    seq = [0, 8, 0, 7, 0, 3, 0, 3, 0, 7, 0, 0]
    res = align(make_logp(seq), ["palla"], VOCAB)
    assert res == [(1, 10)]


def test_align_parola_none_in_mezzo():
    seq = [0, 1, 0, 2, 0, 3, 0, 4, 0, 0, 3, 0, 5, 0, 6, 0, 7, 0]
    # "123" si normalizza a vuoto; "zzz" ha caratteri assenti dal vocab
    res = align(make_logp(seq), ["sole", "123", "zzz", "luna"], VOCAB)
    assert res == [(1, 8), None, None, (10, 17)]


def test_align_T_troppo_corto():
    assert align(make_logp([0] * 7), ["sole", "luna"], VOCAB) == [None, None]
    assert align(make_logp([3, 3]), ["ll"], VOCAB) == [None]  # la doppia vuole un blank in mezzo


def test_align_canto_veloce_senza_blank():
    """Un fotogramma per lettera basta: i blank non sono obbligatori e le parole non si sovrappongono."""
    seq = [1, 2, 3, 4, 3, 5, 6, 7]
    assert align(make_logp(seq), ["sole", "luna"], VOCAB) == [(0, 4), (4, 8)]


def test_align_T_zero():
    logp = np.zeros((0, V))
    assert align(logp, ["sole"], VOCAB) == [None]


def test_align_senza_parole():
    assert align(make_logp([0, 1, 0]), [], VOCAB) == []


def test_align_un_brano_lungo_sta_in_poca_memoria():
    """Otto minuti con tutto il testo: prima servivano oltre 2 GB."""
    import tracemalloc
    logp = np.log(np.random.default_rng(1).dirichlet(np.ones(V), 24000)).astype(np.float32)
    tracemalloc.start()
    align(logp[:3000], ["sole", "luna", "nasello"] * 60, VOCAB)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 3000 * (2 * 15 * 60) * 3  # pochi byte per stato e fotogramma (erano 17)


def test_align_non_modifica_logp():
    logp = make_logp([0, 1, 0, 2, 0])
    copia = logp.copy()
    align(logp, ["so"], VOCAB)
    np.testing.assert_array_equal(logp, copia)


def test_fill_gaps_none_all_inizio():
    assert fill_gaps([None, (2.0, 3.0)], 0.0, 5.0) == [(0.0, 2.0), (2.0, 3.0)]


def test_fill_gaps_none_in_mezzo():
    assert fill_gaps([(0.0, 1.0), None, (3.0, 4.0)], 0.0, 5.0) == [
        (0.0, 1.0), (1.0, 3.0), (3.0, 4.0),
    ]


def test_fill_gaps_none_alla_fine():
    assert fill_gaps([(0.0, 1.0), None], 0.0, 5.0) == [(0.0, 1.0), (1.0, 5.0)]


def test_fill_gaps_due_none_di_fila():
    assert fill_gaps([(0.0, 1.0), None, None, (4.0, 5.0)], 0.0, 6.0) == [
        (0.0, 1.0), (1.0, 2.5), (2.5, 4.0), (4.0, 5.0),
    ]


def test_fill_gaps_tutte_none():
    assert fill_gaps([None, None, None], 0.0, 3.0) == [
        (0.0, 1.0), (1.0, 2.0), (2.0, 3.0),
    ]


def test_fill_gaps_spazio_nullo():
    # due parole note adiacenti: la None resta valida con inizio == fine
    assert fill_gaps([(0.0, 1.0), None, (1.0, 2.0)], 0.0, 2.0) == [
        (0.0, 1.0), (1.0, 1.0), (1.0, 2.0),
    ]
    # intervallo vuoto
    assert fill_gaps([None], 2.0, 2.0) == [(2.0, 2.0)]


def test_fill_gaps_vuota():
    assert fill_gaps([], 0.0, 1.0) == []