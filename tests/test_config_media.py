import json
from pathlib import Path

import pytest

from karaoke.config import Settings
from karaoke.lyrics.media import MediaKind, classify, find_lrc, read_text_guess


def test_settings_roundtrip(tmp_path):
    p = tmp_path / "c.json"
    Settings(lyrics_delay_ms=-150, mic_mode="mixer", reverb=40).save(p)
    s = Settings.load(p)
    assert (s.lyrics_delay_ms, s.mic_mode, s.reverb) == (-150, "mixer", 40)


def test_settings_missing_corrupt_and_unknown(tmp_path):
    assert Settings.load(tmp_path / "no.json") == Settings()
    bad = tmp_path / "b.json"
    bad.write_text("{non json")
    assert Settings.load(bad) == Settings()
    bad.write_text('{"reverb": 7, "campo_futuro": 1, "mic_mode": "boh"}')
    s = Settings.load(bad)
    assert s.reverb == 7 and s.mic_mode == "usb"


@pytest.mark.parametrize("text", ["{non json", "[]", "null", "\0\0\0\0"])
def test_ruined_settings_start_again_and_are_kept_aside(tmp_path, text):
    p = tmp_path / "config.json"
    p.write_text(text)
    s = Settings.load(p)
    assert s == Settings() and s.broken.read_text() == text and not p.exists()
    s.save(p)
    assert Settings.load(p) == Settings() and Settings.load(p).broken is None and s.broken.exists()


def test_unreadable_settings_are_not_overwritten(tmp_path, monkeypatch):
    """Un antivirus o una cartella sincronizzata possono negare la lettura: il file è buono e non va perso al prossimo salvataggio."""
    p = tmp_path / "config.json"
    Settings(reverb=7).save(p)
    with monkeypatch.context() as m:
        m.setattr(type(p), "read_text", lambda *_a, **_k: (_ for _ in ()).throw(PermissionError()))
        s = Settings.load(p)
    s.save(p)
    assert Settings.load(s.broken).reverb == 7


def test_wrong_values_go_back_to_default_one_by_one(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"reverb": "tanto", "base_volume": 33, "mic_muted": 1, "theme": None, "sites": {}, "duet_auto": True,
                             "mics": ["x", {"input": 5, "volume": "alto"}, {"input": "Uno", "volume": 40, "muted": True}],
                             "mic_output_device": 3}))
    s = Settings.load(p)
    assert (s.reverb, s.base_volume, s.mic_muted, s.theme, s.sites, s.duet_auto) == (25, 33, False, "Rosso", None, True)
    assert s.mics == [{}, {}, {"input": "Uno", "volume": 40, "muted": True}] and s.mic_output_device == 3 and s.broken is None
    p.write_text('{"mics": "Uno"}')
    assert Settings.load(p).mics is None


def test_settings_survive_a_save_that_fails_halfway(tmp_path, monkeypatch):
    p = tmp_path / "c.json"
    Settings(reverb=7).save(p)

    def full_disk(self, text, **kw):
        with open(self, "w", encoding="utf-8") as f:
            f.write(text[:20])
        raise OSError("disco pieno")
    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.raises(OSError):
        Settings(reverb=90).save(p)
    assert Settings.load(p).reverb == 7


def test_classify():
    assert classify("a.MP4") is MediaKind.VIDEO and classify("a.mkv") is MediaKind.VIDEO
    assert classify("a.flac") is MediaKind.AUDIO and classify("a.m4a") is MediaKind.AUDIO
    assert classify("a.exe") is None and classify("a.zip") is None


def test_find_lrc_and_encoding(tmp_path):
    song = tmp_path / "x.mp3"
    song.write_bytes(b"")
    assert find_lrc(song) is None
    lrc = tmp_path / "x.lrc"
    lrc.write_bytes("[00:01.00]perché".encode("cp1252"))
    assert find_lrc(song) == lrc
    assert "perché" in read_text_guess(lrc)
    for enc in ("utf-16", "utf-8-sig"):  # il Blocco note di Windows chiama il primo «Unicode»
        lrc.write_bytes("[00:01.00]perché".encode(enc))
        assert read_text_guess(lrc) == "[00:01.00]perché"
    lrc.write_bytes(b"\xfe\xff" + "[00:01.00]perché".encode("utf-16-be"))
    assert read_text_guess(lrc) == "[00:01.00]perché"
