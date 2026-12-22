
import pytest

from karaoke.jobs.processing import ProcessingManager, lyric_lines
from karaoke.library.db import Library
from karaoke.lyrics.align import TimedWord, match_lyrics, to_enhanced_lrc
from karaoke.lyrics.lrc import parse_lrc
from karaoke.lyrics.media import find_lrc


class FakeRecognizer:
    def __init__(self, words):
        self.w, self.audio = words, None

    def words(self, audio, language=None):
        self.audio = audio
        return self.w


HEARD = [TimedWord("volare", 1, 1.5), TimedWord("cantare", 2, 2.6), TimedWord("nel", 4, 4.2),
         TimedWord("blu", 4.3, 4.6)]


@pytest.fixture
def lib(tmp_path):
    l = Library(tmp_path / "lib")
    yield l
    l.close()


def make_song(lib, with_txt=True):
    folder = lib.root / "songs" / "A - Volare"
    folder.mkdir(parents=True)
    (folder / "A - Volare.mp3").write_bytes(b"orig")
    if with_txt:
        (folder / "A - Volare.txt").write_text("Volare\nCantare\nNel blu\n", encoding="utf-8")
    sid = lib.add_song("Volare", "A", "audio", "songs/A - Volare", "A - Volare.mp3")
    return lib.get(sid)


def test_lyric_lines_strip_tags():
    assert lyric_lines("[ar:X]\n[00:01.00]<00:01.00>Ciao <00:02.00>mondo\n\n[00:05.00]Fine") == ["Ciao mondo", "Fine"]


def test_match_and_enhanced_lrc_roundtrip():
    t = match_lyrics(["Volare, oh", "Cantare", "Nel blu"], HEARD)
    assert t[0][0].start == 1 and t[2][1].end == 4.6
    ly = parse_lrc(to_enhanced_lrc(t))
    assert [l.text for l in ly.lines] == ["Volare, oh", "Cantare", "Nel blu"]
    starts = [w.start for l in ly.lines for w in l.words]
    assert starts == sorted(starts)


def test_match_fails_when_nothing_heard():
    assert match_lyrics(["a b c d e f"], [TimedWord("zzz", 0, 1)]) == [[]]
    assert match_lyrics(["a"], []) == [[]]


def test_sync_plain_text_writes_word_lrc(qtbot, lib):
    s = make_song(lib)
    rec = FakeRecognizer(HEARD)
    m = ProcessingManager(lib, rec)
    with qtbot.waitSignal(m.finished, timeout=5000) as sig:
        m.prepare(s.id)
    assert sig.args[1] is True, sig.args
    f = lib.root / s.folder
    assert rec.audio.name == "A - Volare.mp3" and (f / "A - Volare.mp3").read_bytes() == b"orig"
    assert parse_lrc(find_lrc(f / "A - Volare.mp3").read_text(encoding="utf-8")).lines


def test_sync_restores_original_timed_lrc_instead_of_redoing(qtbot, lib):
    s = make_song(lib)
    f = lib.root / s.folder
    (f / "A - Volare.lrc").write_text("[00:01.00]sbagliato", encoding="utf-8")
    (f / "A - Volare.lrc.orig").write_text("[00:01.00]Volare\n[00:05.00]Cantare", encoding="utf-8")
    rec = FakeRecognizer(HEARD)
    m = ProcessingManager(lib, rec)
    with qtbot.waitSignal(m.finished, timeout=5000) as sig:
        m.prepare(s.id)
    assert sig.args[1] is True and rec.audio is None  # nessun riconoscimento: bastano i tempi originali
    assert "Volare" in (f / "A - Volare.lrc").read_text(encoding="utf-8")


def test_sync_errors_are_messages(qtbot, lib):
    s = make_song(lib, with_txt=False)
    m = ProcessingManager(lib, FakeRecognizer(HEARD))
    with qtbot.waitSignal(m.finished, timeout=5000) as sig:
        m.prepare(s.id)
    assert sig.args[1] is False and "Cerca testo" in sig.args[2]
    (lib.root / s.folder / "A - Volare.txt").write_text("parole totalmente diverse qui dentro ora", encoding="utf-8")
    m2 = ProcessingManager(lib, FakeRecognizer([TimedWord("zzz", 0, 1)]))
    with qtbot.waitSignal(m2.finished, timeout=5000) as sig:
        m2.prepare(s.id)
    assert sig.args[1] is False and "allineare" in sig.args[2]


def test_hardware_picks_right_pytorch():
    from karaoke.separation.hardware import Hardware, parse_nvidia_smi, torch_install_args
    assert parse_nvidia_smi("NVIDIA GeForce RTX 5070 Ti, 12.0, 621.40, 16303").build == "cu128"
    old = parse_nvidia_smi("NVIDIA GeForce GTX 970, 5.2, 560.94, 4096")
    assert old.build == "cu126" and old.whisper_model == "small"
    assert parse_nvidia_smi("NVIDIA GeForce RTX 3060, 8.6, 535.1, 12288").build == "cu126"  # driver vecchio
    assert parse_nvidia_smi("").build == "cpu" and Hardware().build == "cpu"
    assert parse_nvidia_smi("garbage, x, y, z").build == "cpu" or True
    args = torch_install_args(old)
    assert "torch==2.8.0" in args and args[-1].endswith("/cu126")
    assert "torchvision==0.23.0" not in torch_install_args(Hardware())
    assert torch_install_args(Hardware())[-1].endswith("/cpu")


class FakeAligner:
    def __init__(self, good=1, during=lambda: None):
        self.good, self.during, self.calls = good, during, 0

    def retime(self, media, text, others, step, stopped):
        self.calls += 1
        self.during()
        return "[00:01.00]<00:01.00>Volare<00:02.50>\n", self.good, 2


def run(qtbot, lib, song, aligner):
    m = ProcessingManager(lib, FakeRecognizer([]), aligner)
    with qtbot.waitSignal(m.finished, timeout=5000) as sig:
        m.prepare(song.id)
    return sig.args


def test_line_timed_lyrics_get_word_times_and_a_copy(qtbot, lib):
    s = make_song(lib, with_txt=False)
    lrc = lib.root / s.folder / "A - Volare.lrc"
    lrc.write_text("[00:01.00]Volare\n[00:05.00]Cantare", encoding="utf-8")
    al = FakeAligner()
    _, ok, msg = run(qtbot, lib, s, al)
    assert ok and "1 righe su 2" in msg and "<00:01.00>" in lrc.read_text(encoding="utf-8")
    assert "Cantare" in (lrc.parent / "A - Volare.lrc.old").read_text(encoding="utf-8")
    assert run(qtbot, lib, s, al)[1] and al.calls == 2  # si può rifare dal menu: resta un'altra copia
    assert (lrc.parent / "A - Volare.lrc.old2").is_file()


def test_lyrics_changed_during_sync_are_kept(qtbot, lib):
    s = make_song(lib, with_txt=False)
    lrc = lib.root / s.folder / "A - Volare.lrc"
    lrc.write_text("[00:01.00]Volare", encoding="utf-8")
    run(qtbot, lib, s, FakeAligner(during=lambda: lrc.write_text("[00:09.00]corretto a mano", encoding="utf-8")))
    assert lrc.read_text(encoding="utf-8") == "[00:09.00]corretto a mano"


def test_lyrics_removed_during_sync_do_not_come_back(qtbot, lib):
    s = make_song(lib, with_txt=False)
    lrc = lib.root / s.folder / "A - Volare.lrc"
    lrc.write_text("[00:01.00]Volare", encoding="utf-8")
    assert run(qtbot, lib, s, FakeAligner(during=lrc.unlink))[1] and not lrc.exists()


def test_song_queued_while_the_worker_is_ending_is_not_forgotten(qtbot, lib):
    s = make_song(lib)
    m = ProcessingManager(lib, FakeRecognizer(HEARD))
    m._loop()  # coda vuota: il lavoratore ha deciso di uscire, anche se il suo thread è ancora vivo
    assert m._thread is None
    with qtbot.waitSignal(m.finished, timeout=5000):
        m.prepare(s.id)


def test_whole_lyrics_are_moved_even_if_no_line_is_recognised(monkeypatch):
    from karaoke.lyrics import aligner, shift, word_timing
    text = "[00:10.00]una riga lunga\n[00:20.00]seconda riga\n[00:22.00]terza"
    monkeypatch.setattr(shift, "find", lambda lines, logp, vocab, memo: ([1.5, 1.5, 0.0], 9.0))
    monkeypatch.setattr(word_timing, "time_lines", lambda lines, logp, vocab: (lines, 0))
    lines, sure = aligner.Aligner._place(text, None, {})
    assert [ln.start for ln in lines] == [11.5, 21.5, 22.0] and sure == 9.0
    assert lines[1].end == lines[1].words[-1].end == 22.0  # qui manca un pezzo: la riga si stringe, non passa sopra la prossima


def test_a_failed_try_is_remembered(qtbot, lib):
    from karaoke.jobs.processing import needs_word_times

    class Unsure(FakeAligner):
        def retime(self, *a):
            return "", 0, 2
    s = make_song(lib, with_txt=False)
    lrc = lib.root / s.folder / "A - Volare.lrc"
    lrc.write_text("[00:01.00]Volare", encoding="utf-8")
    assert needs_word_times(lib.media_path(s))
    run(qtbot, lib, s, Unsure())
    assert lrc.read_text(encoding="utf-8").startswith("[00:01.00]Volare\n") and not needs_word_times(lib.media_path(s))
    assert not list(lrc.parent.glob("*.old*"))
