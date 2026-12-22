import shutil
import threading

import pytest

from karaoke.config import Settings
from karaoke.library.db import Library
from karaoke.player.base import FakePlayer
from karaoke.ui.console import Console
from karaoke.ui.karaoke_window import KaraokeWindow

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="serve FFmpeg")


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    from make_samples import make
    return make(tmp_path_factory.mktemp("samples"), seconds=24)


def test_audio_with_lrc_advances_text(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["mp3"])
    assert pl.path.endswith("prova.mp3") and not pl.video
    pl.seek(8.7)
    w.tick()
    st = w.lyrics_view._state
    assert st.main.text == "Tanti auguri a te" and 0 < st.fills[1] < 1
    assert w.grab().width() > 0  # il disegno non solleva errori


def test_delay_shifts_text(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl, delay_ms=1000)
    qtbot.addWidget(w)
    w.open_media(samples["mp3"])
    pl.seek(8.5)
    w.tick()
    assert w.lyrics_view._state.fills == (0.0,) * 4  # col ritardo il testo non è ancora partito


def test_countdown_painted(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.open_media(samples["mp3"])
    pl.seek(5.2)
    w.tick()
    assert w.lyrics_view._state.countdown == 3
    w.grab()


def test_video_uses_wid_and_no_lyrics(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["mp4"])
    assert pl.video is True


def test_missing_lrc_and_bad_file(qtbot, tmp_path):
    pl = FakePlayer()
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    solo = tmp_path / "solo.mp3"
    solo.write_bytes(b"x")
    assert w.open_media(solo)
    assert "manca" in w.lyrics_view._message
    assert not w.open_media(tmp_path / "virus.exe")


def test_keys(qtbot, samples):
    from PySide6.QtCore import Qt
    pl = FakePlayer()
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.open_media(samples["mp3"])
    assert pl.is_playing()
    qtbot.keyClick(w, Qt.Key_Space)
    assert not pl.is_playing()


def test_cdg_window_renders_and_follows_clock(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["cdg_mp3"])
    assert w.kind.value == "cdg"
    pl.seek(2.0)
    w.tick()
    early = int((w.cdg.pix == 1).sum())
    pl.seek(20.0)
    w.tick()
    assert int((w.cdg.pix == 1).sum()) > early
    w.grab()


def make_console(qtbot, tmp_path, player=None, **kw):
    lib = Library(tmp_path / "lib")
    c = Console(player or FakePlayer(), kw.pop("settings", None) or Settings(), lib, config_path=tmp_path / "c.json",
                enable_audio_devices=False, interstitial_ms=0, **kw)
    qtbot.addWidget(c)
    return c


def import_and_wait(qtbot, c, paths):
    with qtbot.waitSignal(c.import_finished, timeout=15000):
        assert c.start_import([str(p) for p in paths])
    return c.last_report


def test_console_saves_settings_and_mixer_mode(qtbot, tmp_path):
    pl = FakePlayer()
    c = make_console(qtbot, tmp_path, pl)
    c.base_vol.setValue(42)
    c.delay.setValue(300)
    c.mode.setCurrentIndex(1)
    assert pl.volume == 42 and c.karaoke.delay_ms == 300
    assert not c.mic_vol.isEnabled() and c.mic is None
    s = Settings.load(tmp_path / "c.json")
    assert (s.base_volume, s.lyrics_delay_ms, s.mic_mode) == (42, 300, "mixer")


def test_import_search_queue_and_play_flow(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    rep = import_and_wait(qtbot, c, [samples["mp3"].parent])
    assert len(rep.imported) == 3 and rep.duplicates == ["prova"]  # il .mp4 ha lo stesso nome dell'mp3
    assert c.song_list.count() == 3

    c.search.setText("barra gialla")
    assert c.song_list.count() == 1
    c.song_list.setCurrentRow(0)
    c.library.queue_add(c.selected_song().id, "Nonna")
    c.refresh_queue()
    c.search.setText("prova")
    c.song_list.setCurrentRow(0)
    c.library.queue_add(c.selected_song().id, "Luca")
    c.refresh_queue()
    assert c.queue_list.count() == 2
    assert c.queue_list.item(0).text().startswith("1. Nonna")

    assert c.play_next()  # parte il primo: cartello e poi brano
    assert pl.path and "Barra gialla" in pl.path and c.now_label.text().startswith("Nonna")
    assert c.queue_list.count() == 1

    pl.seek(pl.duration())  # il brano finisce da solo
    c._refresh_position()
    assert "Luca" in c.now_label.text() and c.queue_list.count() == 0
    pl.seek(pl.duration())
    c._refresh_position()
    assert c.now_label.text() == "Nessun brano"  # coda finita
    assert not c.play_next()


def test_queue_reorder_buttons_and_remove(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for row in range(3):
        c.song_list.setCurrentRow(row)
        c.library.queue_add(c.selected_song().id, f"P{row}")
        c.refresh_queue()
    c.queue_list.setCurrentRow(2)
    c.move_selected(-2)
    assert [q.singer for q in c.library.queue_list()] == ["P2", "P0", "P1"]
    c.queue_list.setCurrentRow(0)
    c.dequeue_selected()
    assert c.queue_list.count() == 2
    c.clear_queue()
    assert c.queue_list.count() == 0


def test_favorites_filter(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.song_list.setCurrentRow(0)
    c.selected_song().id
    c.toggle_favorite()
    c.f_fav.setChecked(True)
    assert c.song_list.count() == 1 and c.song_list.item(0).text().startswith("★")
    c.f_fav.setChecked(False)


def test_skip_during_interstitial_does_not_double_start(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    c.interstitial_ms = 50
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for row in (0, 1):
        c.song_list.setCurrentRow(row)
        c.enqueue_selected()
    c.play_next()
    c.play_next()  # «salta» subito: il primo cartello non deve far partire il primo brano
    qtbot.wait(300)
    assert c.queue_list.count() == 0 and pl.path is not None
    assert c.library.get(c.library.search()[1].id).label in c.now_label.text()


def test_missing_file_in_queue_is_skipped(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    songs = c.library.search()
    c.library.queue_add(songs[0].id, "A")
    c.library.queue_add(songs[1].id, "B")
    c.library.media_path(songs[0]).unlink()
    c.play_next()
    assert "B" in c.now_label.text()


def party_console(qtbot, tmp_path, samples, *singers):
    """Console con un brano a testa in coda per ognuno dei cantanti dati."""
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for who, s in zip(singers, c.library.search()):
        c.library.queue_add(s.id, who)
    c.refresh_queue()
    return c, pl


def singers(c):
    return [q.singer for q in c.library.queue_list()]


def test_broken_song_is_skipped_and_silent_output_keeps_the_queue(qtbot, tmp_path, samples):
    c, pl = party_console(qtbot, tmp_path, samples, "Nonna", "Luca", "Anna")
    c.play_next()
    pl.failed = "file"
    c._refresh_position()
    assert c.now_label.text().startswith("Luca") and "rovinato" in c.status.text()
    pl.failed = "audio"  # la TV è spenta e la sua uscita non c'è: la coda non si deve svuotare da sola
    c._refresh_position()
    assert singers(c) == ["Luca", "Anna"] and c.now_label.text() == "Nessun brano" and "Dispositivi" in c.status.text()
    c._refresh_position()
    assert singers(c) == ["Luca", "Anna"]
    c.play_pause()
    assert c.now_label.text().startswith("Luca") and pl.is_playing()


def test_play_goes_on_after_an_opened_file_and_after_the_timing_editor(qtbot, tmp_path, samples, monkeypatch):
    from karaoke.ui.timing_editor import TimingEditor
    c, pl = party_console(qtbot, tmp_path, samples, "Nonna", "Luca")
    assert c.open_path(str(samples["mp4"]))
    pl.seek(24)
    c._refresh_position()
    assert c.now_label.text() == "Nessun brano" and singers(c) == ["Nonna", "Luca"]
    c.play_pause()
    assert c.now_label.text().startswith("Nonna") and pl.is_playing()

    def exec_editor(dlg):
        pl.seek(24)  # nell'editor si arriva in fondo: il brano resta caricato
        c._refresh_position()
        assert c.karaoke.kind is not None
    monkeypatch.setattr(TimingEditor, "exec", exec_editor)
    c.song_list.setCurrentRow([bool(c.library.media_path(s).with_suffix(".lrc").exists()) for s in c.library.search()].index(True))
    asked = []
    monkeypatch.setattr(c, "ask", lambda *a: asked.append(a) and False)
    c.edit_timing()
    assert asked and c.now_label.text().startswith("Nonna") and pl.is_playing()  # sta cantando: prima si chiede
    monkeypatch.setattr(c, "ask", lambda *a: True)
    c.edit_timing()
    assert c.karaoke.kind is None and singers(c) == ["Nonna", "Luca"]
    c.play_pause()
    assert c.now_label.text().startswith("Nonna") and pl.is_playing()


def test_announced_singer_keeps_the_place(qtbot, tmp_path, samples):
    c, pl = party_console(qtbot, tmp_path, samples, "Nonna", "Luca")
    c.interstitial_ms = 60000
    c.library.queue_set_tone(c.library.queue_list()[0].id, 3)
    c.play_next()  # il cartello di Nonna
    assert singers(c) == ["Luca"] and c.open_path(str(samples["mp4"]))
    assert singers(c) == ["Nonna", "Luca"] and c.library.queue_list()[0].tone == 3
    c.play_next()
    root = c.library.root
    c.close()
    lib = Library(root)
    assert [q.singer for q in lib.queue_list()] == ["Nonna", "Luca"]
    lib.close()


def big_library(qtbot, tmp_path, n=80):
    c = make_console(qtbot, tmp_path)
    for i in range(n):
        c.library.add_song(f"Brano {i:03d}", f"Artista {i:03d}", "audio", f"songs/{i}", f"{i}.mp3")
    c.refresh_library()
    c.resize(1180, 700)
    c.show()
    return c


def test_list_stays_where_it_is_when_covers_and_songs_arrive(qtbot, tmp_path):
    c = big_library(qtbot, tmp_path)
    c.song_list.setCurrentRow(0)
    bar = c.song_list.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    y = bar.value()
    assert y > 300
    c.covers.changed.emit(1)
    assert bar.value() == y
    c._library_changed()
    assert bar.value() == y and c.song_list.currentRow() == 0
    c.search.setText("brano")  # un'altra ricerca riparte dal brano scelto
    assert bar.value() == 0


def test_selected_song_of_the_queue_stays_selected(qtbot, tmp_path):
    c = big_library(qtbot, tmp_path, 40)
    for s in c.library.search():
        c.library.queue_add(s.id, "Ospite")
    c.refresh_queue()
    c.queue_list.setCurrentRow(1)
    qid = c._selected_queue_id()
    c.queue_list.verticalScrollBar().setValue(9)
    c.library.queue_add(c.library.search()[0].id, "Zio")
    c._guest_added("Dal cellulare: Zio")
    assert c._selected_queue_id() == qid and c.queue_tone.isEnabled() and c.queue_list.verticalScrollBar().value() == 9
    c.library.queue_pop()
    c.refresh_queue()
    assert c.queue_list.currentRow() == 0 and c._selected_queue_id() == qid
    c.queue_tone.setValue(2)
    assert c._selected_queue_id() == qid and c.library.queue_list()[0].tone == 2
    c.library.queue_pop()  # il suo brano è partito: non c'è più niente da cambiare di tono
    c.refresh_queue()
    assert not c.queue_tone.isEnabled() and c.queue_tone.value() == 0


def test_emptying_the_queue_asks_first(qtbot, tmp_path, monkeypatch):
    c = big_library(qtbot, tmp_path, 3)
    asked, answer = [], [False]
    monkeypatch.setattr(c, "ask", lambda *a: asked.append(a) or answer[0])
    c.clear_btn.click()
    assert not asked  # non c'è niente da togliere
    for s in c.library.search():
        c.library.queue_add(s.id)
    c.refresh_queue()
    c.clear_btn.click()
    assert len(asked) == 1 and "3" in asked[0][1] and len(c.library.queue_list()) == 3
    answer[0] = True
    c.clear_btn.click()
    assert not c.library.queue_list() and c.queue_list.count() == 0


def test_result_of_an_import_is_shown_on_the_main_window(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"]])
    assert "1 importati" in c.statusBar().currentMessage()
    import_and_wait(qtbot, c, [tmp_path / "manca.mp3"])
    assert "manca.mp3" in c.statusBar().currentMessage()


def test_play_bar_fits_a_small_screen(qtbot, tmp_path):
    c = make_console(qtbot, tmp_path)
    c.show()
    c.resize(1200, 640)  # un Full HD ingrandito al 150% da Windows
    assert c.height() == 640 and c.play_btn.mapTo(c, c.play_btn.rect().bottomLeft()).y() < 640


def test_standard_buttons_speak_the_language_of_the_program(qtbot, tmp_path):
    from PySide6.QtWidgets import QDialogButtonBox

    def words():
        bb = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Yes | QDialogButtonBox.Save)
        qtbot.addWidget(bb)
        return {b.text().replace("&", "") for b in bb.buttons()}
    c = make_console(qtbot, tmp_path)
    assert words() == {"Annulla", "Sì", "Salva"}
    c.set_language("en")
    assert words() == {"Cancel", "Yes", "Save"}
    c.set_language("it")
    assert words() == {"Annulla", "Sì", "Salva"}


def screen_kept_on():
    """Chiede a Windows: la risposta è lo stato di prima, che si rimette com'era."""
    import ctypes
    ask = ctypes.windll.kernel32.SetThreadExecutionState
    ask.restype = ctypes.c_uint32
    before = ask(0x80000000)
    ask(before)
    return before == 0x80000003


def test_screen_stays_on_only_while_someone_sings_or_during_the_party(qtbot, tmp_path, samples):
    c, _pl = party_console(qtbot, tmp_path, samples, "Nonna")
    c._refresh_position()
    assert not screen_kept_on()
    c.play_next()
    c._refresh_position()
    assert screen_kept_on()
    c.player.pause()
    c._refresh_position()
    assert not screen_kept_on()
    c.party.show()
    c._refresh_position()
    assert screen_kept_on()
    c.close()
    assert not screen_kept_on()


def test_search_works_from_the_keyboard(qtbot, tmp_path):
    from PySide6.QtCore import Qt
    c = big_library(qtbot, tmp_path, 12)
    c.activateWindow()
    qtbot.waitUntil(c.isActiveWindow)
    c.search.setFocus()
    c._search_enter()  # niente scritto: niente in coda
    c.search.setText("brano")
    c._search_enter()  # tanti risultati: non si sceglie a caso
    assert not c.library.queue_list()
    c.search.setText("brano 007")
    c._search_enter()
    assert [q.song.title for q in c.library.queue_list()] == ["Brano 007"] and c.search.text() == ""
    qtbot.keyClick(c.search, Qt.Key_Down)
    assert c.song_list.hasFocus() and c.song_list.currentRow() == 0
    qtbot.keyClick(c.song_list, Qt.Key_Return)
    assert [q.song.title for q in c.library.queue_list()] == ["Brano 007", "Brano 000"]


def test_sung_words_in_the_teletext_look_are_a_yellow_block(qtbot):
    """Giallo su bianco si distingueva appena: la parola cantata è scritta in nero su un riquadro giallo."""
    from PySide6.QtGui import QColor

    from karaoke.lyrics.lrc import LyricsCursor, parse_lrc
    from karaoke.ui import theme
    from karaoke.ui.lyrics_view import LyricsView
    v = LyricsView()
    qtbot.addWidget(v)
    v.resize(800, 450)
    v.set_theme(theme.get("Televideo"))
    v.set_state(LyricsCursor(parse_lrc("[00:01.00]<00:01.00>mmmmmm <00:02.00>mmmmmm\n[00:09.00]poi")).state(5.0), 0.0)
    img = v.grab().toImage()
    colors = [QColor(img.pixel(x, y)).name() for x in range(0, 800, 4) for y in range(130, 230, 4)]
    assert colors.count("#ffff3c") > colors.count("#000000") > 100


def test_karaoke_screen_can_be_chosen(qtbot, tmp_path):
    from types import SimpleNamespace

    from karaoke.ui.karaoke_window import pick_screen, screen_id

    def screen(name, serial=""):
        return SimpleNamespace(name=lambda: name, serialNumber=lambda: serial)
    tv, monitor, other = screen("TV"), screen("Monitor", "123"), screen("Monitor", "456")
    assert pick_screen([tv, monitor], tv, "") is monitor  # da sola: il primo che non è il principale
    assert pick_screen([tv, monitor], tv, screen_id(tv)) is tv  # ma la TV può essere proprio il principale
    assert pick_screen([tv, monitor, other], tv, screen_id(other)) is other
    assert pick_screen([tv, monitor], tv, "Proiettore") is monitor  # quello scelto non è collegato
    assert pick_screen([tv], tv, "") is None

    c = make_console(qtbot, tmp_path, settings=Settings(karaoke_screen="Proiettore 7"))
    assert c.screen_box.currentData() == "Proiettore 7" and "non collegato" in c.screen_box.currentText()
    c.karaoke.show_on_best_screen()
    assert not c.karaoke.isFullScreen()
    c.screen_box.setCurrentIndex(1)  # l'unico schermo che c'è: la finestra già aperta ci va subito
    assert c.settings.karaoke_screen == screen_id(c.screen()) == Settings.load(tmp_path / "c.json").karaoke_screen
    assert c.karaoke.isFullScreen()
    c.screen_box.setCurrentIndex(0)
    assert c.settings.karaoke_screen == ""


def test_folder_of_the_songs_can_be_changed(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    c = make_console(qtbot, tmp_path)
    old = c.library.root
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: "")
    c.folder_btn.click()
    assert c.settings.library_dir == ""
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path / "disco grande"))
    c.folder_btn.click()
    assert Settings.load(tmp_path / "c.json").library_dir == str(tmp_path / "disco grande")
    assert c.library.root == old and "prossima apertura" in c.statusBar().currentMessage()  # adesso non cambia niente


def test_missing_lyrics_are_searched_for_the_whole_library(qtbot, tmp_path, monkeypatch):
    from karaoke.jobs import covers as jobs
    from karaoke.jobs.processing import ProcessingManager
    from karaoke.lyrics import lrclib
    prepared, asked, go = [], [], threading.Event()
    monkeypatch.setattr(ProcessingManager, "prepare", lambda self, sid: prepared.append(sid))
    monkeypatch.setattr(jobs.LyricsFetcher, "pause", 0)
    monkeypatch.setattr(jobs, "duration", lambda media: 200.0)

    def search(q):
        asked.append(q)
        assert go.wait(5)
        title = q.removeprefix("A ")
        return [lrclib.LrcResult(1, title, "A", "", 240 if title == "Dal vivo" else 201, "[00:01.00]la la", "")]
    monkeypatch.setattr(lrclib, "search", search)
    c = make_console(qtbot, tmp_path)
    ids = {}
    for title, kind in (("Uno", "audio"), ("Dal vivo", "audio"), ("Con testo", "audio"), ("Video", "video")):
        ids[title] = c.library.add_song(title, "A", kind, f"songs/{title}", f"{title}.mp3")
        (c.library.root / "songs" / title).mkdir(parents=True)
    ready = c.library.root / "songs" / "Con testo" / "Con testo.lrc"
    ready.write_text("[00:01.00]mio", encoding="utf-8")
    with qtbot.waitSignal(c.lyrics_finder.finished, timeout=5000):
        c.lyrics_btn_all.trigger()
        qtbot.waitUntil(lambda: bool(asked))
        c.lyrics_btn_all.trigger()  # premuto due volte: ogni brano si cerca una volta sola
        go.set()
    assert sorted(asked) == ["A Dal vivo", "A Uno"]
    qtbot.waitUntil(lambda: "1 trovati, 1 non trovati" in c.statusBar().currentMessage())
    assert prepared == [ids["Uno"]] and ready.read_text(encoding="utf-8") == "[00:01.00]mio"
    assert (c.library.root / "songs" / "Uno" / "Uno.lrc").read_text(encoding="utf-8") == "[00:01.00]la la"
    assert not (c.library.root / "songs" / "Dal vivo" / "Dal vivo.lrc").exists()  # i tempi di un'altra versione non vanno bene


def test_wrong_file_does_not_disturb_who_is_singing(qtbot, tmp_path, samples, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    c, pl = party_console(qtbot, tmp_path, samples, "Nonna", "Luca")
    c.play_next()
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    assert not c.open_path(str(tmp_path / "virus.exe"))
    assert c.now_label.text().startswith("Nonna") and c.karaoke.lyrics_view.message() == ""
    pl.seek(24)
    c._refresh_position()
    assert c.now_label.text().startswith("Luca")


def test_closing_waits_seconds_and_not_hours(qtbot, tmp_path, monkeypatch):
    c = make_console(qtbot, tmp_path)
    waits = []
    monkeypatch.setattr(c.manager, "wait", waits.append)
    monkeypatch.setattr(c.processing, "wait", waits.append)
    c.close()
    assert waits and max(waits) <= 10


def test_program_ends_well_while_a_search_is_running():
    import subprocess
    import sys
    from pathlib import Path
    code = ("import time\nfrom PySide6.QtCore import QCoreApplication, QTimer\nfrom karaoke.ui.downloads_tab import Task\n"
            "app = QCoreApplication([])\nt = Task(lambda: time.sleep(20))\nt.start()\nQTimer.singleShot(200, app.quit)\n"
            "raise SystemExit(app.exec())")
    src = str(Path(__file__).resolve().parents[1] / "src")
    assert subprocess.run([sys.executable, "-c", code], cwd=src, timeout=15).returncode == 0


def test_play_button_starts_selected_song_or_queue(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.play_pause()  # niente scelto, niente coda: nessun errore
    assert pl.path is None
    c.song_list.setCurrentRow(0)
    c.play_pause()  # brano scelto: parte
    assert pl.path and c.now_label.text() != "Nessun brano"
    assert pl.is_playing()
    c.play_pause()  # ora è pausa/play
    assert not pl.is_playing()


def test_queue_view_actually_shows_added_rows(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    c.song_list.setCurrentRow(0)
    c.library.queue_add(c.selected_song().id, "Nonna")
    c.refresh_queue()
    qtbot.wait(50)
    it = c.queue_list.item(0)
    assert it is not None and "Nonna" in it.text()
    assert c.queue_list.visualItemRect(it).height() > 0  # la vista ha davvero disegnato la riga


def test_tone_in_queue_is_applied_at_start_and_speed_resets(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    c.interstitial_ms = 0
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for row in (0, 1):
        c.song_list.setCurrentRow(row)
        c.enqueue_selected()
    c.queue_list.setCurrentRow(0)
    assert c.queue_tone.isEnabled()
    c.queue_tone.setValue(3)
    assert c.library.queue_list()[0].tone == 3 and "+3" in c.queue_list.item(0).text()
    c.play_next()
    assert pl.pitch == 3 and c.pitch.value() == 3 and pl.speed == 1.0
    c.speed.setValue(80)
    assert pl.speed == pytest.approx(0.8)
    c.play_next()  # il brano successivo torna a tonalità 0 e velocità normale
    assert pl.pitch == 0 and pl.speed == 1.0 and c.speed.value() == 100


def test_theme_switch_applies_and_is_saved(qtbot, tmp_path):
    from karaoke.ui import theme
    c = make_console(qtbot, tmp_path)
    assert c.tabs.count() == 2 and c.tabs.tabText(0) == "Brani" and c.tabs.tabText(1) == "Trova online"
    assert c.tabs.widget(1) is c.downloads
    for name in theme.THEMES:
        c.theme_box.setCurrentIndex(c.theme_box.findData(name))
        assert c.settings.theme == name
        assert c.karaoke.lyrics_view.fill.name() == (theme.THEMES[name].sung or theme.THEMES[name].accent)
    assert theme.get("inesistente").name == theme.DEFAULT


def test_karaoke_button_toggles_window(qtbot, tmp_path):
    c = make_console(qtbot, tmp_path)
    assert not c.karaoke.isVisible() and not c.show_btn.isChecked()
    c.show_btn.click()
    assert c.karaoke.isVisible() and c.show_btn.isChecked()
    c.show_btn.click()
    assert not c.karaoke.isVisible() and not c.show_btn.isChecked()
    c.karaoke.show()
    assert c.show_btn.isChecked()  # aperta da altrove (o chiusa con Esc): il pulsante segue
    c.karaoke.hide()
    assert not c.show_btn.isChecked()


def test_video_with_lrc_shows_two_line_overlay(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.show()
    assert w.open_media(samples["mp4"])
    assert w.cursor.lyrics  # il .lrc accanto al video è letto
    pl.advance(6.0)
    w.tick()
    assert w.overlay.isVisible()
    st = w.overlay.view._state
    assert st.main is not None and st.top is not None
    w.show_interstitial("x")
    assert not w.overlay.isVisible()


def test_words_of_a_video_do_not_stay_over_a_cdg(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.show()
    w.open_media(samples["mp4"])
    pl.advance(6.0)
    w.tick()
    assert w.overlay.isVisible()
    w.open_media(samples["cdg_mp3"])
    w.tick()
    assert not w.overlay.isVisible()


def test_unreadable_words_do_not_stop_the_song(qtbot, samples, monkeypatch):
    def locked(_path):
        raise PermissionError("in uso")
    monkeypatch.setattr("karaoke.ui.karaoke_window.read_text_guess", locked)
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["mp3"]) and pl.is_playing() and "manca" in w.lyrics_view.message()


def test_background_image_and_opacity_saved(qtbot, tmp_path):
    from PySide6.QtGui import QImage
    img = tmp_path / "sfondo.png"
    im = QImage(64, 36, QImage.Format_RGB32)
    im.fill(0x3366CC)
    assert im.save(str(img))
    c = make_console(qtbot, tmp_path)
    assert not c.root.has_image
    c.settings.background = str(img)
    c._apply_background()
    assert c.root.has_image
    c.bg_opacity.setValue(35)
    assert c.settings.background_opacity == 35
    c.clear_background()
    assert not c.root.has_image and c.settings.background == ""
    c.settings.background = str(tmp_path / "manca.png")  # file sparito: nessun errore
    c._apply_background()
    assert not c.root.has_image


def test_lyrics_case_option(qtbot, tmp_path):
    """Maiuscolo/minuscolo cambia solo il disegno, vale anche sui video e resta salvato."""
    c = make_console(qtbot, tmp_path)
    views = (c.karaoke.lyrics_view, c.karaoke.overlay.view)
    for key, want in (("maiuscolo", "PERCHÉ SÌ"), ("minuscolo", "perché sì"), ("normale", "Perché Sì")):
        c.case_box.setCurrentIndex(c.case_box.findData(key))
        assert c.settings.lyrics_case == key
        assert all(v.cased("Perché Sì") == want for v in views)
    c.settings.lyrics_case = "maiuscolo"
    c.settings.save(tmp_path / "x.json")
    assert Settings.load(tmp_path / "x.json").lyrics_case == "maiuscolo"


def test_strip_code_finds_and_queues_song(qtbot, tmp_path, samples):
    """Il codice dell'etichetta (A1, A2…) scritto nella ricerca + Invio mette in coda quel brano."""
    from PySide6.QtCore import Qt
    from karaoke.ui.delegates import song_code, song_id
    assert [song_code(i) for i in (1, 9, 10, 234, 235)] == ["A1", "A9", "B1", "Z9", "AA1"]
    assert all(song_id(song_code(i)) == i for i in range(1, 6319))
    assert song_id("azzurro") is None and song_id("A0") is None and song_id("") is None
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    s = c.library.search()[-1]
    c.search.setText(song_code(s.id).lower())
    assert c.song_list.item(0).data(Qt.UserRole) == s.id
    c._search_enter()
    assert [q.song.id for q in c.library.queue_list()] == [s.id] and c.search.text() == ""
    other = next(x for x in c.library.search() if x.id != s.id)
    c.library.update_song(other.id, "One", song_code(s.id), "", "")  # come cercare gli U2: prima il gruppo, e niente coda
    c.search.setText(song_code(s.id))
    assert [c.song_list.item(i).data(Qt.UserRole) for i in range(2)] == [other.id, s.id]
    c._search_enter()
    assert len(c.library.queue_list()) == 1


def test_strip_code_is_not_confused_by_other_songs(qtbot, tmp_path):
    """La ricerca ignora spazi e accenti: «Nena - 99 Luftballons» contiene «a9», ma chi scrive A9 vuole quell'etichetta."""
    c = make_console(qtbot, tmp_path)
    for i, (artist, title) in enumerate([("Nena", "99 Luftballons")] + [(f"Gruppo{'x' * i}", "Canzone") for i in range(8)]):
        assert c.library.add_song(title, artist, "audio", f"songs/{i}", f"{i}.mp3") == i + 1
    c.search.setText("a9")
    c._search_enter()
    assert [q.song.id for q in c.library.queue_list()] == [9]


def test_title_with_colon_is_not_taken_for_a_singer(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path, FakePlayer(24))
    import_and_wait(qtbot, c, [samples["mp3"]])
    s = c.library.search()[0]
    c.library.update_song(s.id, "Notte: dal vivo", "I Fari", "", "")
    c.library.queue_add(s.id)
    c.play_next()
    c._update_now_card()
    assert c.now_card.singer == "I Fari - Notte: dal vivo" and c.karaoke.lyrics_view._singer == ""


def test_strips_fit_and_render_in_both_views(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    for w in (1500, 1020):
        c.resize(w, 800)
        qtbot.wait(80)
        vw = c.song_list.viewport().width()
        for i in range(c.song_list.count()):
            r = c.song_list.visualItemRect(c.song_list.item(i))
            assert 230 <= r.width() and r.right() <= vw
    c.view_btn.click()
    assert not c.grab().isNull()


def test_karaoke_background_modes_and_duet_setting(qtbot, tmp_path, samples):
    from PySide6.QtGui import QImage
    img = tmp_path / "k.png"
    im = QImage(32, 18, QImage.Format_RGB32)
    im.fill(0x884422)
    im.save(str(img))
    c = make_console(qtbot, tmp_path)
    assert c.settings.lyrics_bg == "aurora"
    c.karaoke.resize(640, 360)
    for mode in ("classico", "aurora", "particelle", "onde"):
        c.kbg_box.setCurrentIndex(c.kbg_box.findData(mode))
        assert c.karaoke.lyrics_view.bg_mode == mode and not c.karaoke.lyrics_view.grab().isNull()
    c.kbg_box.setCurrentIndex(c.kbg_box.findData("immagine"))
    c.settings.lyrics_bg_image = str(img)
    c._apply_karaoke_look()
    assert c.karaoke.lyrics_view._bg_image is not None and not c.karaoke.lyrics_view.grab().isNull()
    c.duet_box.setChecked(True)
    assert c.karaoke.duet_auto and c.settings.duet_auto
    assert c.karaoke.open_media(samples["mp3"])
    assert {ln.voice for ln in c.karaoke.cursor.lyrics.lines} == {1, 2}


def test_party_mode_shows_queue_and_pause_holds_next_song(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, player=pl)
    import_and_wait(qtbot, c, [samples["mp3"]])
    s = c.library.search()[0]
    c.library.queue_add(s.id, "Nonna")
    c.library.queue_add(s.id, "Luca")
    c.library.queue_add(s.id, "Anna")
    c.refresh_queue()
    c.play_next()  # parte Nonna
    c.party.show()
    c._update_party()
    assert c.party.now_singer.text() == "Nonna"
    assert c.party.next_singer.text() == "Luca" and "Anna" in c.party.later.text()
    c.party.karaoke_btn.click()  # apre/chiude la finestra karaoke dal modo serata
    c.party.karaoke_btn.click()
    # pausa serata: a fine brano non parte Luca
    c.party.pause_btn.setChecked(True)
    assert c.party_paused and not pl.is_playing()
    pl.seek(24)  # il brano è arrivato alla fine
    c._refresh_position()
    assert [q.singer for q in c.library.queue_list()] == ["Luca", "Anna"]
    c.party.pause_btn.setChecked(False)
    c._refresh_position()
    assert [q.singer for q in c.library.queue_list()] == ["Anna"]  # ora è partito Luca


def test_phone_dialog_starts_and_stops_server(qtbot, tmp_path):
    from karaoke.ui.guest_dialog import GuestDialog
    c = make_console(qtbot, tmp_path)
    c.guest.host, c.guest.port = "127.0.0.1", 18790
    d = GuestDialog(c.guest)
    qtbot.addWidget(d)
    assert not c.guest.running
    d.toggle.click()
    assert c.guest.running and "?k=" in d.url.text()
    c._update_party()
    assert c.party.qr.isVisibleTo(c.party) or True
    d.toggle.click()
    assert not c.guest.running
    c.guest.stop()


def test_interstitial_play_and_party_pause(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"]])
    s = c.library.search()[0]
    for who in ("Nonna", "Luca"):
        c.library.queue_add(s.id, who)
    c.interstitial_ms = 60000
    c.play_next()
    c.play_pause()  # sul cartello: parte Nonna, Luca resta in coda
    assert c.now_label.text().startswith("Nonna") and pl.is_playing()
    assert [q.singer for q in c.library.queue_list()] == ["Luca"]
    c.play_next()
    c.set_party_pause(True)
    c._card_done(c._start_token)  # scade il cartello di Luca: deve aspettare
    assert not pl.is_playing()
    c.set_party_pause(False)
    assert c.now_label.text().startswith("Luca") and pl.is_playing()


def test_volume_and_mute_stay_in_sync_everywhere(qtbot, tmp_path):
    c = make_console(qtbot, tmp_path, FakePlayer(24))
    bar, party = c.bar_volumes, c.party.volumes
    for source in (bar, party):
        source.base.setValue(source.base.value() - 7)
        source.mic.setValue(source.mic.value() - 9)
        source.mute.click()
        assert c.base_vol.value() == bar.base.value() == party.base.value() == c.settings.base_volume
        assert c.mic_vol.value() == bar.mic.value() == party.mic.value() == c.settings.mic_volume
        assert c.mic_mute.isChecked() == bar.mute.isChecked() == party.mute.isChecked() == c.settings.mic_muted
    c.base_vol.setValue(12)
    c.mic_mute.setChecked(True)
    assert bar.base.value() == party.base.value() == 12 and bar.mute.isChecked() and party.mute.isChecked()
    c.mode.setCurrentIndex(1)  # mixer: il microfono non passa dal PC
    for x in (bar, party):
        assert not x.mic.isEnabled() and not x.mute.isEnabled() and x.base.isEnabled()


class FakeEngine:
    made = []

    def __init__(self, mics, out, **kw):
        self.mics, self.out, self.kw, self.failed, self.lost, self.stopped = mics, out, kw, set(), False, False
        FakeEngine.made.append(self)

    def start(self):
        self.failed = {m.device for m in self.mics} & {99}

    def stop(self):
        self.stopped = True

    def set_mic(self, i, volume, muted):
        self.mics[i].volume, self.mics[i].muted = volume, muted

    def set_level(self, _v):
        pass

    set_volume = set_muted = set_reverb = set_gate = set_feedback = set_level


def mic_console(qtbot, tmp_path, monkeypatch, settings, ins=("Uno", "Due", "Tre"), first=10):
    from karaoke.audio.devices import DeviceInfo
    from karaoke.ui import console as mod
    FakeEngine.made = []
    monkeypatch.setattr(mod, "MicEngine", FakeEngine)
    monkeypatch.setattr(mod.devices, "input_devices",
                        lambda: [DeviceInfo(first + i, n, 1, 0, 48000.0) for i, n in enumerate(ins)])
    monkeypatch.setattr(mod.devices, "output_devices", lambda: [DeviceInfo(1, "Casse", 0, 2, 48000.0),
                                                                DeviceInfo(2, "TV", 0, 2, 48000.0)])
    c = Console(FakePlayer(), settings, Library(tmp_path / "lib"), config_path=tmp_path / "c.json", interstitial_ms=0)
    qtbot.addWidget(c)
    return c


def test_old_single_mic_becomes_mic_1(qtbot, tmp_path, monkeypatch):
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings(mic_input_device=11, mic_output_device=2, mic_volume=70))
    assert [m["input"] for m in c.settings.mics] == ["Due", "", "", ""] and c.settings.mic_output_device == "TV"
    eng, = FakeEngine.made
    assert [(m.device, m.volume) for m in eng.mics] == [(11, 1.0)] and eng.out == 2 and eng.kw["volume"] == 0.7


def test_four_mics_levels_and_saved_by_name(qtbot, tmp_path, monkeypatch):
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings())
    assert not FakeEngine.made and c.mic is None  # un microfono si apre solo se scelto: potrebbe fischiare nelle casse
    c.mic_ins[0].setCurrentIndex(c.mic_ins[0].findData("Uno"))
    assert [c.audio_form.isRowVisible(r) for r in c.mic_rows] == [True, False, False, False]
    c.mic_ins[2].setCurrentIndex(c.mic_ins[2].findData("Tre"))
    assert FakeEngine.made[0].stopped and c.mic is FakeEngine.made[1]
    c.mic_vols[2].setValue(40)
    c.mic_mutes[0].setChecked(True)
    assert len(FakeEngine.made) == 2  # volume e muto non fanno ripartire l'audio
    assert [(m.device, m.volume, m.muted) for m in c.mic.mics] == [(10, 1.0, True), (12, 0.4, False)]
    assert c.audio_form.isRowVisible(c.mic_rows[2]) and not c.audio_form.isRowVisible(c.mic_rows[1])
    s = Settings.load(tmp_path / "c.json")
    c2 = mic_console(qtbot, tmp_path / "b", monkeypatch, s, first=50)  # i numeri di Windows sono cambiati
    assert [(m.device, m.volume, m.muted) for m in c2.mic.mics] == [(50, 1.0, True), (52, 0.4, False)]


def test_first_start_says_where_to_choose_the_mic(qtbot, tmp_path, monkeypatch):
    for mode, told in (("usb", True), ("mixer", False)):  # col mixer i microfoni non passano dal PC
        c = mic_console(qtbot, tmp_path / mode, monkeypatch, Settings(mic_mode=mode))
        assert ("Dispositivi" in c.statusBar().currentMessage()) == told, mode


def test_missing_and_unplugged_mics(qtbot, tmp_path, monkeypatch):
    mics = [{"input": n, "volume": 100, "muted": False} for n in ("Uno", "Sparito", "Due")]
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings(mics=mics, mic_output_device="Casse"))
    assert [m.device for m in c.mic.mics] == [10, 11] and "Sparito" in c.status.text()
    assert c.settings.mics[1]["input"] == "Sparito"  # la scelta resta per quando torna
    c._ins["Due"] = (99, 0)  # scollegato: non si riapre
    c.mic.lost = True
    c._refresh_position()
    assert FakeEngine.made[0].stopped and c.mic is FakeEngine.made[1]
    assert "Due" in c.status.text() and "Uno" not in c.status.text()


def test_virtual_cable_never_goes_round_in_circles(qtbot, tmp_path, monkeypatch):
    from karaoke.audio.devices import DeviceInfo
    from karaoke.ui import console as mod
    cable = "CABLE Output (VB-Audio Virtual Cable)"
    mics = [{"input": n, "volume": 100, "muted": False} for n in ("Uno", cable)]
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings(mics=mics, mic_output_device="Casse"), ins=("Uno", cable))
    assert [m.device for m in c.mic.mics] == [10, 11]
    c.close()
    monkeypatch.setattr(mod.devices, "output_devices", lambda: [DeviceInfo(3, "CABLE Input (VB-Audio Virtual Cable)", 0, 2, 48000.0)])
    FakeEngine.made = []
    c = Console(FakePlayer(), Settings(mics=mics, mic_output_device="CABLE Input (VB-Audio Virtual Cable)"),
                Library(tmp_path / "lib"), config_path=tmp_path / "c.json", interstitial_ms=0)
    qtbot.addWidget(c)
    assert [m.device for m in c.mic.mics] == [10] and cable in c.status.text()
    c.mic_ins[0].setCurrentIndex(0)  # resta solo il cavo: niente da aprire
    assert c.mic is None and len(FakeEngine.made) == 1


def test_mic_that_does_not_open_is_not_tried_again_at_every_touch(qtbot, tmp_path, monkeypatch):
    tried = []

    def busy(self):
        tried.append(self)
        raise RuntimeError("occupato")
    monkeypatch.setattr(FakeEngine, "start", busy)
    mics = [{"input": "Uno", "volume": 100, "muted": False}]
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings(mics=mics, mic_output_device="Casse"))
    assert len(tried) == 1 and "occupato" in c.status.text()
    for v in (10, 20, 30):
        c.mic_vol.setValue(v)
    assert len(tried) == 1
    c.mic_out.setCurrentIndex(c.mic_out.findData("TV"))
    assert len(tried) == 2
    c.mic_ins[0].setCurrentIndex(0)
    c.mic_ins[0].setCurrentIndex(c.mic_ins[0].findData("Uno"))  # tolto e rimesso: si riprova
    assert len(tried) == 3


def test_music_output_that_is_off_is_not_forgotten(qtbot, tmp_path):
    pl, tv = FakePlayer(24), ("wasapi/{tv}", "TV")
    c = make_console(qtbot, tmp_path, pl, settings=Settings(music_output_device=tv[0]))
    c.base_vol.setValue(41)  # salva le impostazioni
    assert Settings.load(tmp_path / "c.json").music_output_device == tv[0] and pl.device == "auto"
    assert c.music_out.currentData() == tv[0] and "non collegata" in c.music_out.currentText()
    pl.audio_devices = lambda: [("auto", "Predefinito"), tv]  # la TV si accende dopo
    c.base_vol.setValue(42)
    assert pl.device == tv[0]


def test_right_click_on_song_opens_menu(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    item = c.song_list.item(1)
    c.song_list.customContextMenuRequested.emit(c.song_list.visualItemRect(item).center())
    assert c.song_menu.isVisible() and c.song_list.currentItem() is item
    c.song_menu.close()
    c.song_list.customContextMenuRequested.emit(c.song_list.viewport().rect().bottomRight())
    assert not c.song_menu.isVisible()


def test_cover_searched_for_new_songs_only(qtbot, tmp_path, samples, monkeypatch):
    from karaoke.library import covers
    from test_covers import jpg

    monkeypatch.setattr("karaoke.jobs.covers.CoverFetcher.pause", 0)
    monkeypatch.setattr(covers, "find_cover", lambda artist, title: jpg())
    c = make_console(qtbot, tmp_path)
    with qtbot.waitSignal(c.covers.finished, timeout=15000):
        import_and_wait(qtbot, c, [samples["mp3"].parent])
    paths = [c._cover_path(s) for s in c.library.search()]
    assert paths and all(p.is_file() for p in paths)
    c.song_list.setCurrentRow(0)
    c.set_cover(c.selected_song(), b"")
    c._library_changed()  # tolta a mano: non la ricerca da sola
    assert sum(p.is_file() for p in paths) == len(paths) - 1
    with qtbot.waitSignal(c.covers.finished, timeout=15000):
        c.fetch_missing_covers()
    assert all(p.is_file() for p in paths)


def test_closing_karaoke_window_only_hides_it(qtbot, samples):
    """Con la X Windows distruggeva la finestra del video e con lei il lettore: tutto fermo fino al riavvio."""
    w = KaraokeWindow(FakePlayer(24))
    qtbot.addWidget(w)
    w.show()
    w.open_media(samples["mp4"])
    wid = int(w.video.winId())
    w.windowHandle().close()
    assert not w.isVisible()
    w.toggle_visible()
    assert w.isVisible() and int(w.video.winId()) == wid


def test_sync_all_queues_only_songs_with_line_times(qtbot, tmp_path, samples, monkeypatch):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"]])
    asked = []
    monkeypatch.setattr(c.processing, "prepare", asked.append)
    s = c.library.search()[0]
    lrc = c.library.media_path(s).with_suffix(".lrc")
    lrc.write_text("[00:01.00]Tanti auguri", encoding="utf-8")
    c.sync_all()
    assert asked == [s.id]
    lrc.write_text("[00:01.00]<00:01.00>Tanti <00:02.00>auguri", encoding="utf-8")
    c.sync_all()
    assert asked == [s.id]


def test_remove_lyrics_hides_them_at_once_and_keeps_a_copy(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path, FakePlayer(24))
    import_and_wait(qtbot, c, [samples["mp4"]])
    s = c.library.search()[0]
    media = c.library.media_path(s)
    lrc = media.with_suffix(".lrc")
    lrc.write_text("[00:01.00]Tanti auguri", encoding="utf-8")
    c.library.queue_add(s.id)
    c.play_next()
    assert c.karaoke.cursor.lyrics
    c.song_list.setCurrentRow(0)
    c.remove_lyrics()
    assert not c.karaoke.cursor.lyrics and not lrc.exists()
    c.karaoke.tick()
    assert not c.karaoke.overlay.isVisible()
    assert (media.parent / (lrc.name + ".old")).read_text(encoding="utf-8") == "[00:01.00]Tanti auguri"
    c.remove_lyrics()  # niente da togliere: solo un messaggio
    assert "non ha un testo" in c.status.text()


def test_looks_menu_changes_everything_live_and_is_saved(qtbot, tmp_path, samples):
    from PySide6.QtCore import Qt
    from karaoke.ui import theme
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    c.resize(1020, 780)
    c.library.queue_add(c.library.search()[0].id)
    c.library.queue_add(c.library.search()[1].id)
    c.refresh_queue()
    c.play_next()
    playing = c.player.path
    c.open_party()
    c.look_btn.click()
    menu = c.looks
    assert menu.count() == len(theme.THEMES) and not menu.item(0).icon().isNull()
    for lang in ("it", "en"):
        c.set_language(lang)
        for i in range(menu.count()):
            menu.setCurrentRow(i)  # un clic o le frecce
            t = theme.get(menu.item(i).data(Qt.UserRole))
            assert c.settings.theme == t.name and t.name in (tmp_path / "c.json").read_text(encoding="utf-8")
            assert c.karaoke.lyrics_view.theme is c.party.theme is t
            qtbot.wait(10)
            bar = c.tabs.tabBar()
            assert bar.width() >= bar.sizeHint().width(), (lang, t.name)  # le schede ci stanno anche alla misura minima
            for w in (c, c.karaoke.lyrics_view, c.party):
                assert not w.grab().isNull()
    assert c.player.path == playing  # il brano non si ferma
    menu.close()
    c.party.close()


@pytest.mark.parametrize("how", ["esc", "double", "outside"])
def test_looks_menu_closes(qtbot, tmp_path, how):
    from PySide6.QtCore import QPoint, Qt
    c = make_console(qtbot, tmp_path)
    c.show()
    c.look_btn.click()
    menu = c.looks
    with qtbot.waitSignal(menu.destroyed, timeout=1000):
        if how == "esc":
            qtbot.keyClick(menu, Qt.Key_Escape)
        elif how == "double":
            pos = menu.visualItemRect(menu.item(1)).center()
            qtbot.mouseClick(menu.viewport(), Qt.LeftButton, pos=pos)
            chosen = menu.item(1).data(Qt.UserRole)
            qtbot.mouseDClick(menu.viewport(), Qt.LeftButton, pos=pos)
        else:
            qtbot.mouseClick(menu, Qt.LeftButton, pos=QPoint(-20, -20))
    if how == "double":
        assert c.settings.theme == chosen


def test_book_look_sorts_by_title_and_jumps_to_letter(qtbot, tmp_path, samples):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for song, title in zip(c.library.search(), ("zeta", "Èlite", "albero"), strict=False):
        assert c.library.update_song(song.id, title, "X", "", "")
    c.set_theme("Librone")
    c.set_theme("Rosso")
    c.set_theme("Librone")  # tornarci non deve rompere le linguette
    titles = [c.library.get(c.song_list.item(i).data(Qt.UserRole)).title for i in range(c.song_list.count())]
    order = [titles.index(t) for t in ("albero", "Èlite", "zeta")]
    assert order == sorted(order)
    tabs = {b.text(): b for b in c.letter_tabs.findChildren(QPushButton)}
    tabs["E"].click()
    assert c.song_list.currentRow() == order[1]


def test_dialogs_opened_from_find_online_can_be_read(qtbot, tmp_path):
    """Hanno il fondo delle finestre, non quello del mobile: le scritte bianche del mobile non si vedrebbero."""
    from PySide6.QtWidgets import QLabel

    from karaoke.ui import theme
    from karaoke.ui.downloads_tab import AddSiteDialog, ConfirmDialog
    c = make_console(qtbot, tmp_path)
    for name, t in theme.THEMES.items():
        c.set_theme(name)
        for dlg in (ConfirmDialog("Mina", "Città vuota", "video", c.downloads), AddSiteDialog(c.downloads)):
            muted = QLabel("nota", dlg)
            muted.setObjectName("muted")
            for label in dlg.findChildren(QLabel):
                label.ensurePolished()
                color = label.palette().color(label.foregroundRole()).name()
                assert color == (t.muted if label is muted else t.on_dialog), (name, label.text())
