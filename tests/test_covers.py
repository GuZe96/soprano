import json

from PySide6.QtCore import QBuffer, QByteArray
from PySide6.QtGui import QImage

from karaoke.library import covers


def jpg(size=800, height=None):
    img = QImage(size, height or size, QImage.Format_RGB32)
    img.fill(0xff3366)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "JPG")
    return bytes(data)


def hit(artist, title, url="https://x/100x100bb.jpg"):
    return {"artistName": artist, "trackName": title, "artworkUrl100": url}


def test_only_matching_results_are_accepted():
    res = [hit("Other", "Whiplash"), hit("Architects", "Whiplash")]
    assert covers.pick_url(res, "Architects", "Whiplash") == "https://x/600x600bb.jpg"
    assert covers.pick_url(res[:1], "Architects", "Whiplash") is None
    assert covers.pick_url([hit("Van Halen", "Jump (Remaster)")], "", "jump")
    assert covers.pick_url([hit("Kris Kross", "Jumping")], "", "jump") is None
    assert covers.pick_url([hit("Architects", "Whiplash", "file:///c:/x")], "Architects", "Whiplash") is None


def test_find_and_save(tmp_path):
    def get(url):
        return json.dumps({"results": [hit("A", "B")]}).encode() if "search?" in url else jpg()

    assert covers.save_cover(tmp_path, covers.find_cover("A", "B", get))
    assert QImage(str(tmp_path / covers.NAME)).width() == 600
    assert not covers.save_cover(tmp_path, b"not an image")
    assert not covers.save_cover(tmp_path / "gone", jpg())


def test_candidates_from_both_sources_and_one_broken():
    def get(url):
        if "itunes" in url:
            return json.dumps({"results": [dict(hit("A", "B"), collectionName="Disco")] * 2}).encode()
        if "api.deezer" in url:
            return json.dumps({"data": [{"artist": {"name": "C"}, "album": {
                "title": "D", "cover_medium": "https://d/m.jpg", "cover_xl": "https://d/xl.jpg"}}]}).encode()
        return jpg(10)

    assert covers.candidates("c d", get)[0][0] == "C\nD"  # prima l'artista cercato
    found = covers.candidates("x", get)
    assert [(label, url) for label, _, url in found] == [("A\nDisco", "https://x/600x600bb.jpg"),
                                                         ("C\nD", "https://d/xl.jpg")]

    def only_deezer(url):
        if "itunes" in url:
            raise OSError
        return get(url)
    assert len(covers.candidates("a b", only_deezer)) == 1


def test_cover_dialog_returns_chosen_image(qtbot):
    from karaoke.ui.cover_dialog import CoverDialog

    dlg = CoverDialog("x", search_fn=lambda q: [("uno", jpg(10), "u1"), ("due", jpg(10), "u2")],
                      download_fn=lambda url: url.encode())
    qtbot.addWidget(dlg)
    dlg.show()
    qtbot.waitUntil(lambda: dlg.list.count() == 2)
    dlg.list.setCurrentRow(1)
    with qtbot.waitSignal(dlg.accepted):
        dlg.use_selected()
    assert dlg.data == b"u2"


def test_covers_in_memory_are_small_and_not_forever(qtbot, tmp_path):
    from karaoke.ui import delegates
    for name, size in (("quadrata", (600, 600)), ("larga", (640, 360)), ("piccola", (120, 120))):
        (tmp_path / f"{name}.jpg").write_bytes(jpg(*size))
    sizes = [(a.width(), a.height()) for a in (delegates.load_art(str(tmp_path / f"{n}.jpg")) for n in ("quadrata", "larga", "piccola"))]
    assert sizes == [(150, 150), (266, 150), (120, 120)]
    assert delegates.load_art(str(tmp_path / "manca.jpg")) is None and delegates.load_art("") is None
    (tmp_path / "rotta.jpg").write_bytes(b"non e' un'immagine")
    assert delegates.load_art(str(tmp_path / "rotta.jpg")) is None
    assert delegates._art.cache_info().maxsize * delegates.ART ** 2 * 4 < 120e6


def test_a_strange_answer_does_not_stop_the_search(qtbot):
    """Una risposta tagliata a metà non è un errore di rete: si salta quel brano e la ricerca resta utilizzabile."""
    from http.client import IncompleteRead
    from types import SimpleNamespace

    from karaoke.jobs.covers import CoverFetcher

    class Finder(CoverFetcher):
        pause = 0

        def _find(self, song):
            if song.id == 1:
                raise IncompleteRead(b"")
            return True
    finder = Finder(None)
    for _ in range(2):
        with qtbot.waitSignal(finder.finished, timeout=3000) as told:
            finder.fetch([SimpleNamespace(id=1), SimpleNamespace(id=2)])
        assert told.args == ["Copertine: 1 trovate, 1 non trovate."]
