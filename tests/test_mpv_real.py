"""Prova con libmpv vera (uscita audio nulla, nessun suono). Saltata se manca la DLL."""
import shutil
import time

import pytest

from karaoke.player.mpv_player import MpvPlayer, libmpv_available

pytestmark = pytest.mark.skipif(not libmpv_available() or shutil.which("ffmpeg") is None,
                                reason="serve vendor/libmpv-2.dll e FFmpeg")


@pytest.fixture
def sample(tmp_path):
    from make_samples import make
    return make(tmp_path, seconds=6)["mp3"]


def wait(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_play_pause_seek(sample):
    p = MpvPlayer(ao="null")
    try:
        p.load(str(sample), video=False)
        assert wait(lambda: p.duration() > 5)
        assert wait(lambda: p.position() > 0.3)
        p.pause()
        assert wait(lambda: not p.is_playing())
        p.seek(4.0)
        assert wait(lambda: abs(p.position() - 4.0) < 0.5)
        p.toggle()
        assert wait(p.is_playing)
        assert wait(p.finished, 6)
    finally:
        p.shutdown()


def test_pitch_and_speed_do_not_break_playback(sample):
    p = MpvPlayer(ao="null")
    try:
        p.load(str(sample), video=False)
        p.set_pitch(3)
        p.set_speed(0.8)
        assert wait(lambda: p.position() > 0.2)
        assert p._get("speed") == pytest.approx(0.8)
        assert "rubberband" in str(p._get("af"))
        p.set_pitch(0)
        assert not p._get("af")
    finally:
        p.shutdown()


def test_broken_file_and_dead_output_are_told_apart(sample, tmp_path):
    bad = tmp_path / "rotto.mp3"
    bad.write_bytes(b"non e' musica" * 500)
    p = MpvPlayer(ao="null")
    try:
        p.load(str(bad), video=False)
        assert wait(lambda: p.failed == "file")
        p.load(str(sample), video=False)
        assert p.failed == "" and wait(lambda: p.position() > 0.3)
        p.stop()
        time.sleep(0.2)
        assert p.failed == "" and not p.finished()
    finally:
        p.shutdown()
    p = MpvPlayer(ao="pcm", ao_pcm_file=str(tmp_path / "manca" / "x.wav"))  # un'uscita che non si apre
    try:
        p.load(str(sample), video=False)
        assert wait(lambda: p.failed == "audio")
    finally:
        p.shutdown()


def test_load_after_mpv_core_died(sample):
    p = MpvPlayer(ao="null")
    try:
        p.load(str(sample), video=False)
        p._mpv.command("quit")
        assert wait(lambda: p._mpv.core_shutdown)
        p.pause(); p.toggle(); p.stop(); p.seek(1); p.set_volume(50); p.set_pitch(1)  # nessuna eccezione
        p.load(str(sample), video=False)
        assert wait(lambda: p.position() > 0.3)
    finally:
        p.shutdown()
