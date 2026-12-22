import sys
import threading

import pytest
from PySide6.QtWidgets import QDialog

from karaoke.config import Settings
from karaoke.downloads.ytdlp_backend import (Cancelled, DownloadError, SearchResult, friendly_error,
                                             is_youtube_url)
from karaoke.jobs.download_manager import DownloadManager
from karaoke.library.db import DONE, ERROR, QUEUED, TODO, Library
from karaoke.sites.sites import PRESETS, download_allowed, sites_from_settings, validate_site


class FakeDownloader:
    def __init__(self):
        self.fail: dict[str, str] = {}
        self.gate: threading.Event | None = None
        self.calls: list[str] = []

    def search(self, query, limit=8):
        return [SearchResult("Volare karaoke", 215, "Canale", "https://youtu.be/abc")]

    def info(self, url):
        return SearchResult("Domenico Modugno - Volare", 200, "x", url)

    def download(self, url, dest_dir, base_name, progress, cancelled, fmt="video", height=0):
        self.calls.append(url)
        self.last = (fmt, height)
        if url in self.fail:
            raise DownloadError(self.fail[url])
        if self.gate:
            for _ in range(200):
                if cancelled():
                    raise Cancelled()
                if self.gate.wait(0.01):
                    break
        dest_dir.mkdir(parents=True, exist_ok=True)
        p = dest_dir / f"{base_name}.mp3"
        p.write_bytes(b"ID3" + b"\0" * 100)
        progress(0.5, "50%")
        return p


@pytest.fixture
def lib(tmp_path):
    l = Library(tmp_path / "lib")
    yield l
    l.close()


def test_wishlist_duplicates_and_status(lib):
    a, why = lib.wish_add("Volare", "Modugno", "https://youtu.be/1")
    assert a and not why
    assert lib.wish_add("volare", "MODUGNO")[1] == "già nella lista"
    assert lib.wish_add("", "x")[0] is None
    lib.wish_set(a, status=QUEUED)
    lib.wish_reset_interrupted()
    w = lib.wish_get(a)
    assert w.status == TODO and "interrotto" in w.message


def test_wish_duplicate_of_library_song(lib, tmp_path):
    f = tmp_path / "Modugno - Volare.mp3"
    f.write_bytes(b"x")
    lib.add_song("Volare", "Modugno", "audio", "Modugno - Volare", "Modugno - Volare.mp3")
    assert lib.wish_add("Volare", "Modugno")[1] == "già in libreria"


def test_youtube_url_and_errors():
    assert is_youtube_url("https://www.youtube.com/watch?v=abc") and is_youtube_url("youtu.be/abc")
    assert not is_youtube_url("https://example.com/watch?v=abc") and not is_youtube_url("volare")
    assert "internet" in friendly_error(Exception("Unable to download webpage: getaddrinfo failed"))
    assert "disponibile" in friendly_error(Exception("Video unavailable"))
    for code in ("403: Forbidden", "429: Too Many Requests"):  # il sito risponde eccome: internet non c'entra
        assert "rifiutato" in friendly_error(Exception(f"Unable to download webpage: HTTP Error {code} (caused by ...)"))


def test_sites_validation_and_filter():
    assert validate_site("A", "https://a.it", "https://a.it/?q={titolo}") == ""
    assert "{titolo}" in validate_site("A", "https://a.it", "https://a.it/?q=")
    assert validate_site("A", "ftp://a.it", "https://a.it/{titolo}")
    assert validate_site("", "https://a.it", "https://a.it/{titolo}")
    assert PRESETS[1].search_for("tu scendi") == "https://songservice.it/mlivecatalogsearch/result/?q=tu%20scendi"
    assert len(sites_from_settings(None)) == 2 and sites_from_settings([{"name": "x"}]) == []
    for ok in ("a.mp3", "a.MP4", "a.zip", "a.lrc", "a.cdg"):
        assert download_allowed(ok)
    for bad in ("setup.exe", "a.bat", "a.msi", "a.js", "a.ps1", "a"):
        assert not download_allowed(bad)


def test_manager_downloads_one_at_a_time_and_imports(qtbot, lib):
    ids = [lib.wish_add(t, "Artista", f"https://youtu.be/{t}")[0] for t in ("Uno", "Due")]
    m = DownloadManager(lib, FakeDownloader())
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        assert m.enqueue(ids) == []
    assert [lib.wish_get(i).status for i in ids] == [DONE, DONE]
    assert lib.count() == 2
    assert lib.get(lib.wish_get(ids[0]).song_id).title == "Uno"
    assert not any((lib.root / "_download").glob("*/*"))  # lavoro ripulito


def test_manager_errors_retry_and_missing_source(qtbot, lib):
    a = lib.wish_add("Rotto", "X", "https://youtu.be/bad")[0]
    b = lib.wish_add("Senza fonte", "X")[0]
    d = FakeDownloader()
    d.fail["https://youtu.be/bad"] = "Il video non è più disponibile."
    m = DownloadManager(lib, d)
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        assert m.enqueue([a, b]) == [b]
    w = lib.wish_get(a)
    assert w.status == ERROR and "disponibile" in w.message
    assert lib.wish_get(b).status == TODO
    d.fail.clear()
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        m.retry(a)
    assert lib.wish_get(a).status == DONE


def test_manager_unexpected_exception_does_not_stop_queue(qtbot, lib):
    class Boom(FakeDownloader):
        def download(self, url, *a, **k):
            if url.endswith("boom"):
                raise RuntimeError("kaboom")
            return super().download(url, *a, **k)
    a = lib.wish_add("A", "X", "https://youtu.be/boom")[0]
    b = lib.wish_add("B", "X", "https://youtu.be/ok")[0]
    m = DownloadManager(lib, Boom())
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        m.enqueue([a, b])
    assert lib.wish_get(a).status == ERROR and lib.wish_get(b).status == DONE


def test_manager_pause_and_cancel(qtbot, lib):
    a = lib.wish_add("A", "X", "https://youtu.be/a")[0]
    b = lib.wish_add("B", "X", "https://youtu.be/b")[0]
    d = FakeDownloader()
    d.gate = threading.Event()
    m = DownloadManager(lib, d)
    m.enqueue([a, b])
    qtbot.waitUntil(lambda: lib.wish_get(a).status == "running", timeout=3000)
    m.pause()
    qtbot.waitUntil(lambda: not m.busy, timeout=3000)
    assert lib.wish_get(a).status == QUEUED and lib.wish_get(b).status == QUEUED  # niente parte da solo
    d.gate.set()
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        m.enqueue([a, b])
    assert lib.wish_get(a).status == DONE and lib.wish_get(b).status == DONE


def test_song_added_while_the_queue_is_ending_is_not_forgotten(qtbot, lib):
    """Il brano arriva quando il ciclo ha appena visto la coda vuota ma il suo thread è ancora vivo."""
    m = DownloadManager(lib, FakeDownloader())
    wid = lib.wish_add("A", "X", "https://youtu.be/a")[0]
    real, adding = m._next, []

    def ending():
        w = real()
        if w is None and not adding:
            adding.append(threading.Thread(target=m.enqueue, args=([wid],)))
            adding[0].start()
            adding[0].join(0.5)
        return w
    m._next = ending
    m._ensure_running()
    qtbot.waitUntil(lambda: lib.wish_get(wid).status == DONE, timeout=3000)
    adding[0].join()


def test_manager_cancel_running(qtbot, lib):
    a = lib.wish_add("A", "X", "https://youtu.be/a")[0]
    d = FakeDownloader()
    d.gate = threading.Event()
    m = DownloadManager(lib, d)
    m.enqueue([a])
    qtbot.waitUntil(lambda: lib.wish_get(a).status == "running", timeout=3000)
    m.cancel(a)
    qtbot.waitUntil(lambda: not m.busy, timeout=3000)
    assert lib.wish_get(a).status == TODO and lib.wish_get(a).message == "annullato"


def test_cancel_pressed_when_the_file_has_just_arrived(qtbot, lib):
    a = lib.wish_add("A", "X", "https://youtu.be/a")[0]

    class LastMoment(FakeDownloader):
        def download(self, *args, **kw):
            file = super().download(*args, **kw)
            m.cancel(a)
            return file
    m = DownloadManager(lib, LastMoment())
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        m.enqueue([a])
    assert lib.wish_get(a).status == TODO and lib.wish_get(a).message == "annullato" and lib.count() == 0


def test_lrclib_parse_save_and_dialog(qtbot, tmp_path):
    from karaoke.lyrics import lrclib
    from karaoke.lyrics.lrc import parse_lrc
    from karaoke.lyrics.media import find_lrc
    data = [{"id": 1, "trackName": "Volare", "artistName": "A", "duration": 215.0, "plainLyrics": "solo testo",
             "syncedLyrics": None},
            {"id": 2, "trackName": "Volare", "artistName": "B", "duration": 200, "plainLyrics": "x",
             "syncedLyrics": "[00:01.00]Volare\n[00:05.00]Cantare"},
            {"id": 3, "trackName": "Strum", "instrumental": True}, "rotto"]
    res = lrclib.parse_results(data)
    assert [r.id for r in res] == [2, 1] and res[0].has_sync and res[0].duration_text == "3:20"
    media = tmp_path / "A - Volare.mp3"
    media.write_bytes(b"x")
    lrclib.save_for_song(media, res[0])
    assert find_lrc(media) is not None and parse_lrc(find_lrc(media).read_text(encoding="utf-8"))
    assert lrclib.save_for_song(media, res[1]).suffix == ".txt"
    find_lrc(media).write_text("[00:02.00]a mano", encoding="utf-8")
    lrclib.save_for_song(media, res[0])
    lrclib.save_for_song(media, res[0])
    assert (tmp_path / "A - Volare.lrc.old").read_text(encoding="utf-8") == "[00:02.00]a mano"
    assert (tmp_path / "A - Volare.lrc.old2").exists()
    from karaoke.ui.lyrics_dialog import LyricsSearchDialog
    d = LyricsSearchDialog("volare", search_fn=lambda q: res)
    qtbot.addWidget(d)
    d.run_search()
    qtbot.waitUntil(lambda: d.tree.topLevelItemCount() == 2, timeout=3000)
    assert d.chosen().id == 2 and "Cantare" in d.preview.toPlainText()


def test_manager_passes_format_and_height(qtbot, lib):
    a = lib.wish_add("Uno", "X", "https://youtu.be/1")[0]
    lib.wish_set(a, fmt="mp3", height=1440)
    d = FakeDownloader()
    m = DownloadManager(lib, d)
    with qtbot.waitSignal(m.finished_all, timeout=5000):
        m.enqueue([a])
    assert d.last == ("mp3", 1440)


def test_download_finds_file_with_brackets_in_name(monkeypatch, tmp_path):
    import yt_dlp
    from karaoke.downloads.ytdlp_backend import YtDlpDownloader
    base = "Queen - Song [Karaoke]"

    class Fake:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def download(self, urls): (tmp_path / f"{base}.mp4").write_bytes(b"x")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", Fake)
    got = YtDlpDownloader().download("u", tmp_path, base, lambda *a: None, lambda: False)
    assert got.name == f"{base}.mp4"


def test_download_gives_the_new_file_and_not_leftovers(monkeypatch, tmp_path):
    """Un download interrotto lascia pezzi con lo stesso nome: il brano consegnato deve essere quello finito adesso."""
    import yt_dlp
    from karaoke.downloads.ytdlp_backend import YtDlpDownloader
    base = "Dr. Dre - Song"
    for left in (f"{base}.f137.mp4", f"{base}.f251.webm.part", f"{base}.m4a", f"{base}.temp.mp4"):
        (tmp_path / left).write_bytes(b"vecchio")
    made = []

    class Fake:
        def __init__(self, opts): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def download(self, urls): (tmp_path / f"{base}{made[-1]}").write_bytes(b"x")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", Fake)
    for ext, fmt in ((".mp3", "mp3"), (".webm", "video"), (".mp4", "video")):
        made.append(ext)
        assert YtDlpDownloader().download("u", tmp_path, base, lambda *a: None, lambda: False, fmt=fmt).name == base + ext


def test_h264_is_preferred_at_the_same_size():
    """A parità di righe YouTube dà AV1, che molti PC decodificano solo a fatica col processore."""
    import yt_dlp
    from karaoke.downloads.ytdlp_backend import VIDEO_SORT, video_format
    formats = [{"format_id": f"{codec}-{h}", "url": "http://x", "ext": "mp4", "vcodec": codec, "acodec": "none", "height": h,
                "width": h * 16 // 9, "tbr": h, "fps": 25} for h in (720, 1080, 2160) for codec in ("avc1.640028", "av01.0.08M.08")
               if not (h == 2160 and codec.startswith("avc1"))]
    formats.append({"format_id": "a", "url": "http://x", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "tbr": 128})
    with yt_dlp.YoutubeDL({"quiet": True, "format": video_format(1080), "format_sort": VIDEO_SORT, "simulate": True}) as y:
        got = y.process_ie_result({"id": "1", "title": "t", "formats": formats, "extractor": "x", "webpage_url": "http://x"}, download=False)
    assert [f["format_id"] for f in got["requested_formats"]] == ["avc1.640028-1080", "a"]


def make_tab(qtbot, lib, downloader=None):
    from karaoke.ui.downloads_tab import DownloadsTab
    d = downloader or FakeDownloader()
    t = DownloadsTab(lib, d, DownloadManager(lib, d), Settings(), None)
    qtbot.addWidget(t)
    return t


class TwoKinds(FakeDownloader):
    def search(self, query, limit=8):
        kar = SearchResult("Modugno - Volare (Karaoke Version)", 215, "Basi", "https://youtu.be/karaoke1")
        orig = SearchResult("Domenico Modugno - Volare (Official Video)", 200, "Modugno", "https://youtu.be/original1")
        return [kar] if query.endswith(" karaoke") else [orig, kar]


def test_one_search_gives_karaoke_and_originals(qtbot, lib):
    t = make_tab(qtbot, lib, TwoKinds())
    t.find("volare")
    qtbot.waitUntil(lambda: t.results.count() == 1, timeout=5000)
    assert "Karaoke" in t.results.itemWidget(t.results.item(0)).result.title
    t.show_combo.setCurrentIndex(1)  # dagli originali spariscono le basi karaoke
    assert [t.results.itemWidget(t.results.item(i)).result.url for i in range(t.results.count())] == \
        ["https://youtu.be/original1"]
    t.find("https://youtu.be/zzz12345")  # un link: solo quel video, senza scelta
    qtbot.waitUntil(lambda: t.results.count() == 1 and t.show_combo.isHidden(), timeout=5000)


def test_download_asks_names_and_original_gets_lyrics(qtbot, lib, monkeypatch):
    from karaoke.lyrics import lrclib
    from karaoke.ui.downloads_tab import ConfirmDialog, guess_names

    assert guess_names("Modugno - Volare (Karaoke Version)") == ("Modugno", "Volare")
    assert guess_names("Architects – Whiplash [Official Music Video]") == ("Architects", "Whiplash")
    assert guess_names("Modugno - Volare | Sing King") == ("Modugno", "Volare")

    asked = []
    monkeypatch.setattr(ConfirmDialog, "exec",
                        lambda dlg: asked.append((dlg.artist.text(), dlg.title.text())) or QDialog.Accepted)
    monkeypatch.setattr(lrclib, "search", lambda q: [
        lrclib.LrcResult(1, "Volare", "Altro", "", 1, "[00:01.00]no", ""),
        lrclib.LrcResult(2, "Volare", "Domenico Modugno", "", 1, "[00:01.00]Volare", "")])
    d = TwoKinds()
    t = make_tab(qtbot, lib, d)
    t.find("volare")
    qtbot.waitUntil(lambda: t.results.count() == 1, timeout=5000)
    t.show_combo.setCurrentIndex(1)
    t.results.itemWidget(t.results.item(0)).video_btn.click()
    assert asked == [("Domenico Modugno", "Volare")] and lib.wish_list()[0].height == 1080
    qtbot.waitUntil(lambda: "testo trovato" in t.msg.text(), timeout=5000)
    song = lib.search()[0]
    assert lib.media_path(song).with_suffix(".lrc").read_text(encoding="utf-8") == "[00:01.00]Volare"
    assert t.downloads.count() == 1 and t.downloads.itemWidget(t.downloads.item(0)).state.text() == "pronto"


def test_words_of_a_link_are_searched_only_for_an_original(qtbot, lib, monkeypatch):
    """Un link incollato sta sempre nella prima lista: conta il titolo del video, non da che parte è arrivato."""
    from karaoke.lyrics import lrclib
    from karaoke.ui.downloads_tab import ConfirmDialog
    asked = []
    monkeypatch.setattr(ConfirmDialog, "exec", lambda dlg: QDialog.Accepted)
    monkeypatch.setattr(lrclib, "search", lambda q: asked.append(q) or [])
    t = make_tab(qtbot, lib)
    t.find("https://youtu.be/originale")
    qtbot.waitUntil(lambda: t.results.count() == 1, timeout=5000)
    t.results.itemWidget(t.results.item(0)).video_btn.click()
    qtbot.waitUntil(lambda: bool(asked), timeout=5000)


def phone_asks(t, url="https://youtu.be/karaoke1", singer="Teo", phone="10.0.0.2", title="Volare"):
    t.from_phone(SearchResult("Modugno - Volare (Karaoke Version)", 215, "Basi", url), "Modugno", title, singer, phone)


def test_song_asked_by_a_phone_is_downloaded_and_handed_over(qtbot, lib):
    d = FakeDownloader()
    d.gate = threading.Event()
    t = make_tab(qtbot, lib, d)
    ready = []
    t.ready_for.connect(lambda sid, who: ready.append((sid, who)))
    phone_asks(t)
    phone_asks(t, singer="Marta", phone="10.0.0.3")  # la stessa canzone: si scarica una volta sola
    qtbot.waitUntil(lambda: bool(d.calls), timeout=5000)
    (one,), (other,) = t.coming("10.0.0.2"), t.coming("10.0.0.9")
    assert one["singer"] == "Teo, Marta" and one["mine"] and not other["mine"]
    t.give_up(one["id"], "10.0.0.9")  # non è sua
    t.give_up(one["id"], "10.0.0.2")  # Teo rinuncia, ma Marta la aspetta ancora
    assert t.coming("10.0.0.3")[0]["singer"] == "Marta"
    d.gate.set()
    qtbot.waitUntil(lambda: bool(ready), timeout=5000)
    song = lib.search()[0]
    assert ready == [(song.id, "Marta")] and len(d.calls) == 1 and not t.coming("10.0.0.3")
    phone_asks(t)  # adesso è in libreria: niente download, subito in coda
    assert ready[1:] == [(song.id, "Teo")] and len(d.calls) == 1


def test_phone_can_give_up_its_own_download(qtbot, lib):
    d = FakeDownloader()
    d.gate = threading.Event()
    t = make_tab(qtbot, lib, d)
    phone_asks(t)
    qtbot.waitUntil(lambda: bool(d.calls), timeout=5000)
    with qtbot.waitSignal(t.manager.finished_all, timeout=5000):
        t.give_up(t.coming("10.0.0.2")[0]["id"], "10.0.0.2")
    assert not lib.search() and not t.coming("10.0.0.2")


def test_failed_download_can_be_retried_or_removed(qtbot, lib):
    a = lib.wish_add("Rotto", "X", "https://youtu.be/bad")[0]
    lib.wish_add("Vecchio titolo senza video", "X")  # residuo della vecchia lista: nascosto, non cancellato
    d = FakeDownloader()
    d.fail["https://youtu.be/bad"] = "Il video non è più disponibile."
    t = make_tab(qtbot, lib, d)
    with qtbot.waitSignal(t.manager.finished_all, timeout=5000):
        t.retry(a)
    qtbot.waitUntil(lambda: "Riprova" in t.downloads.itemWidget(t.downloads.item(0)).buttons)
    assert t.downloads.count() == 1
    t.downloads.itemWidget(t.downloads.item(0)).buttons["Togli"].click()
    assert t.downloads.count() == 0 and len(lib.wish_list()) == 1


def test_video_format_caps_height():
    from karaoke.downloads.ytdlp_backend import video_format
    assert "height<=1080" in video_format(1080) and "height" not in video_format(0)


def test_lyrics_of_the_same_length_come_first():
    """Il primo risultato di LRCLIB può essere di un'altra versione: i suoi tempi non andrebbero a tempo."""
    from karaoke.lyrics import lrclib
    r = [lrclib.LrcResult(1, "V", "A", "", 180, "", "testo"), lrclib.LrcResult(2, "V", "A", "", 245, "[00:01.00]live", ""),
         lrclib.LrcResult(3, "V", "A", "", 201, "[00:01.00]giusto", ""), lrclib.LrcResult(4, "V", "A", "", None, "[00:01.00]?", "")]
    assert [x.id for x in lrclib.by_duration(r, 200.4)] == [3, 2, 4, 1]
    assert lrclib.by_duration(r, 0) == r
    assert lrclib.fits(r[2], 200.4) and not lrclib.fits(r[1], 200.4) and lrclib.fits(r[3], 200.4)


# --- yt-dlp aggiornabile anche nell'exe
@pytest.fixture
def exe(monkeypatch, tmp_path):
    """Finge di essere nell'exe, con la cartella dei programmi in tmp_path; poi rimette i moduli com'erano."""
    from karaoke.downloads import ytdlp_backend as yb
    ours = lambda: [m for m in sys.modules if m.partition(".")[0] in ("yt_dlp", "yt_dlp_ejs")]
    before, path = {m: sys.modules.pop(m) for m in ours()}, list(sys.path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(yb.deps, "bin_dir", lambda: tmp_path / "bin")
    (tmp_path / "bin").mkdir()
    yield yb
    for m in ours():
        del sys.modules[m]
    sys.modules.update(before)
    sys.path[:] = path


def fake_version(folder, version, code=""):
    (folder / "yt_dlp").mkdir(parents=True)
    (folder / "yt_dlp" / "__init__.py").write_text(f"{code}\nclass YoutubeDL:\n    who = '{version}'\n", encoding="utf-8")
    (folder / "yt_dlp" / "version.py").write_text(f"__version__ = '{version}'\n", encoding="utf-8")


def test_newer_downloader_is_used_and_old_ones_are_thrown_away(exe, tmp_path):
    for v in ("2020.01.01", "9998.12.30", "9999.1.2"):
        fake_version(tmp_path / "bin" / f"yt-dlp-{v}", v)
    assert exe.youtube_dl().who == "9999.1.2" and exe.youtube_dl().who == "9999.1.2"
    assert [p.name for p in (tmp_path / "bin").iterdir()] == ["yt-dlp-9999.1.2"]


def test_downloader_that_does_not_start_leaves_the_included_one(exe, tmp_path):
    fake_version(tmp_path / "bin" / "yt-dlp-9999.1.2", "9999.1.2", "from . import version\nimport modulo_che_non_esiste")
    assert not hasattr(exe.youtube_dl(), "who")
    assert "bin" not in str(sys.modules["yt_dlp"].version.__file__) and not any("9999" in p for p in sys.path)


def test_update_of_the_downloader_in_the_exe(exe, tmp_path, monkeypatch):
    import hashlib
    import zipfile
    wheels = {}

    def wheel(name, version, needs=(), python=">=3.11"):
        with zipfile.ZipFile(tmp_path / "w", "w") as z:
            z.writestr(f"{name}/__init__.py", "class YoutubeDL:\n    who = 'nuovo'\n")
            z.writestr(f"{name}-{version}.data/data/share/altro.txt", "x")
        data = (tmp_path / "w").read_bytes()
        wheels[f"https://f/{name}.whl"] = data
        return {"info": {"version": version, "requires_python": python, "requires_dist": list(needs)},
                "urls": [{"packagetype": "sdist", "url": "https://f/x.tar.gz", "digests": {"sha256": "0"}},
                         {"packagetype": "bdist_wheel", "url": f"https://f/{name}.whl",
                          "digests": {"sha256": hashlib.sha256(data).hexdigest()}}]}

    index = {"yt-dlp": wheel("yt_dlp", "9999.01.02", ["requests", 'yt-dlp-ejs==0.9.7; extra == "default"']),
             "yt-dlp-ejs/0.9.7": wheel("yt_dlp_ejs", "0.9.7")}
    monkeypatch.setattr(exe, "_pypi", lambda name: index[name])

    def download(url, dest, sha256, progress, stopped):
        assert hashlib.sha256(wheels[url]).hexdigest() == sha256
        dest.write_bytes(wheels[url])
    monkeypatch.setattr(exe.deps, "download", download)

    text = exe.update_downloader()
    assert "9999.01.02" in text and "prossima apertura" in text
    folder, = (tmp_path / "bin").iterdir()  # niente resti
    assert folder.name == "yt-dlp-9999.01.02" and {p.name for p in folder.iterdir()} == {"yt_dlp", "yt_dlp_ejs"}
    assert exe.youtube_dl().who == "nuovo"  # non ancora usato in questa apertura: vale subito

    wheels.clear()  # adesso è l'ultimo: non si riscarica niente
    assert "già" in exe.update_downloader()
    index["yt-dlp"]["info"].update(version="9999.03.01", requires_python=">=3.99")
    with pytest.raises(DownloadError, match="Soprano"):
        exe.update_downloader()


def test_update_without_internet_says_so(exe, monkeypatch):
    def no_net(*a, **k):
        raise OSError("<urlopen error [Errno 11001] getaddrinfo failed>")
    monkeypatch.setattr(exe.urllib.request, "urlopen", no_net)
    with pytest.raises(DownloadError, match="connessione"):
        exe.update_downloader()
