import pytest

from karaoke.lyrics.lrc import LyricsCursor, parse_lrc, sung_parts

ENH = """[ti:x]
[00:10.00]<00:10.00>Ciao <00:11.00>mondo<00:12.00>
[00:13.00]Riga semplice qui
[00:20.00]Ultima
[00:22.00]
"""


def test_parse_enhanced_words():
    ly = parse_lrc(ENH)
    assert [l.text for l in ly.lines] == ["Ciao mondo", "Riga semplice qui", "Ultima"]
    w = ly.lines[0].words
    assert (w[0].start, w[0].end) == (10.0, 11.0)
    assert (w[1].start, w[1].end) == (11.0, 12.0)


def test_plain_line_words_cover_line():
    ly = parse_lrc(ENH)
    ws = ly.lines[1].words
    assert ws[0].start == 13.0
    assert ws[-1].end == pytest.approx(ly.lines[1].end)
    assert all(a.end == pytest.approx(b.start) for a, b in zip(ws, ws[1:]))


def test_empty_line_closes_previous():
    ly = parse_lrc(ENH)
    assert ly.lines[2].end == 22.0


def test_multiple_tags_and_sorting():
    ly = parse_lrc("[00:30.00][00:10.00]Ritornello\n[00:20.00]Strofa")
    assert [l.text for l in ly.lines] == ["Ritornello", "Strofa", "Ritornello"]
    assert ly.starts == sorted(ly.starts)


def test_offset_and_metadata_ignored():
    ly = parse_lrc("[offset:+500]\n[ar:Chi]\n[00:10.00]Testo")
    assert ly.lines[0].start == pytest.approx(9.5)


def test_garbage_input():
    assert not parse_lrc("")
    assert not parse_lrc("solo testo senza tempi")


def test_seconds_left_are_told_only_in_long_pauses():
    cur = LyricsCursor(parse_lrc(ENH))
    s = cur.state(2.0)
    assert s.main.text == "Ciao mondo" and s.wait == pytest.approx(8.0) and s.intro and set(s.fills) == {0.0}
    cur = LyricsCursor(parse_lrc("[00:10.00]Uno\n[00:30.00]Due\n[00:35.00]Tre"))
    assert cur.state(11.0).wait is None  # sta ancora cantando
    s = cur.state(20.0)
    assert (s.main.text, s.upcoming.text) == ("Due", "Tre") and s.wait == pytest.approx(10.0) and not s.intro
    assert LyricsCursor(parse_lrc("[00:10.00]Uno\n[00:15.00]Due")).state(13.9).wait is None  # pausa corta


def test_cursor_word_fill():
    s = LyricsCursor(parse_lrc(ENH)).state(11.5)
    assert s.main.text == "Ciao mondo" and s.fills == (1.0, pytest.approx(0.5)) and s.wait is None
    assert s.upcoming.text == "Riga semplice qui"


def test_next_line_is_always_on_screen_before_it_is_sung():
    """Chi canta legge avanti: la riga dopo si vede mentre si canta quella prima, e sale appena prima dell'attacco."""
    cur = LyricsCursor(parse_lrc("[00:10.00]Uno\n[00:12.00]Due\n[00:14.00]Tre\n[00:16.00]Quattro\n[00:18.00]Cinque\n"))
    seen, when = {}, {}
    for i in range(950, 2000):
        s = cur.state(i / 100)
        for ln in filter(None, (s.main, s.upcoming)):
            seen.setdefault(ln.text, i / 100)
        when.setdefault(s.main.text, i / 100)
    assert all(ln.start - seen[ln.text] >= 1.7 for ln in cur.lyrics.lines[1:])
    assert when["Tre"] == pytest.approx(13.8) and set(cur.state(13.9).fills) == {0.0}
    assert cur.state(17.0).upcoming.text == "Cinque" and cur.state(18.5).upcoming is None


def test_empty_lyrics_state():
    assert LyricsCursor(parse_lrc("")).state(5).main is None


def test_after_last_line():
    cur = LyricsCursor(parse_lrc(ENH))
    s = cur.state(100.0)
    assert s.main.text == "Ultima" and s.fills == (1.0,) and s.over and not cur.state(21.0).over


def test_sung_parts_leave_out_intro_and_solos():
    ly = parse_lrc("[00:10.00]Uno\n[00:12.00]Due\n[00:14.00]\n[00:40.00]Tre\n[00:42.00]")
    assert sung_parts(ly) == [(10.0, 14.0), (40.0, 42.0)] and sung_parts(parse_lrc("")) == []


def test_voice_prefixes_and_auto_duet_and_roundtrip():
    from karaoke.lyrics.editor_model import to_lrc
    from karaoke.lyrics.lrc import alternate_voices, parse_lrc
    ly = parse_lrc("[00:01.00]M: ciao a tutti\n[00:04.00]F: ciao a te\n[00:07.00]D: insieme\n[00:10.00]senza\n[00:13.00]")
    assert [ln.voice for ln in ly.lines] == [1, 2, 3, 0]
    assert ly.lines[0].text == "ciao a tutti"
    again = parse_lrc(to_lrc(ly.lines))
    assert [ln.voice for ln in again.lines] == [1, 2, 3, 0] and again.lines[1].text == "ciao a te"
    plain = parse_lrc("[00:01.00]uno\n[00:04.00]due\n[00:07.00]tre\n[00:10.00]")
    assert [ln.voice for ln in alternate_voices(plain).lines] == [1, 2, 1]
    assert alternate_voices(ly) is ly  # già con indicazioni: non si tocca


def test_syllables_and_pauses_survive_a_round_trip():
    """Il colore segue le sillabe e si ferma quando la voce si ferma, invece di strisciare fino alla parola dopo."""
    from karaoke.lyrics.editor_model import shift_all, to_lrc
    text = "[00:01.00]M: <00:01.00>al<00:02.00>tri<00:03.00> <00:08.00>due parole<00:09.00>\n"
    ln = parse_lrc(text).lines[0]
    assert ln.text == "altri due parole" and ln.voice == 1
    w = ln.words[0]
    assert (w.start, w.end) == (1.0, 3.0) and [round(w.fill(t), 2) for t in (0.5, 1.5, 2.0, 2.5, 3.0, 7.0)] == \
        [0.0, 0.2, 0.4, 0.7, 1.0, 1.0]
    again = parse_lrc(to_lrc([ln])).lines[0]
    assert again.words[0] == ln.words[0]
    assert [(x.text, x.start) for x in again.words] == [(x.text, pytest.approx(x.start, abs=0.01)) for x in ln.words]
    assert shift_all([ln], 2.0)[0].words[0].fill(4.0) == pytest.approx(0.4)
