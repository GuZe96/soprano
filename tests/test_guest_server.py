import json
import urllib.error
import urllib.request

import pytest

from karaoke.downloads.ytdlp_backend import DownloadError, SearchResult
from karaoke.library.db import Library
from karaoke.web.guest_server import GuestServer, clean_name


def _call(url, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture
def srv(tmp_path, qtbot):
    lib = Library(tmp_path / "lib")
    f = tmp_path / "Volare.mp3"
    f.write_bytes(b"ID3" + b"\0" * 50)
    from karaoke.importer.importer import import_paths
    import_paths(lib, [f])
    s = GuestServer(lib, host="127.0.0.1", port=18765)
    s.start()
    yield s, lib
    s.stop()


def test_requires_token_and_serves_page(srv):
    s, lib = srv
    base = f"http://127.0.0.1:{s.port}"
    assert _call(base + "/")[0] == 403
    assert _call(base + "/api/songs?k=sbagliato")[0] == 403
    code, body = _call(base + f"/?k={s.token}")
    assert code == 200 and b"Soprano" in body and b"@@" not in body
    text = body.decode()
    assert "%%" not in text and 'id="queue"' in text and 'id="list"' in text
    assert _call(base + f"/font?k={s.token}")[0] == 200 and _call(base + "/font")[0] == 403
    assert "Nessun brano trovato" in text
    assert '["Versione karaoke","Originale"]' in text  # si sceglie quale scaricare


def test_search_and_add_to_queue_with_limits(srv, qtbot):
    s, lib = srv
    base = f"http://127.0.0.1:{s.port}"
    k = f"?k={s.token}"
    code, body = _call(base + "/api/songs" + k + "&q=volare")
    songs = json.loads(body)["songs"]
    assert code == 200 and len(songs) == 1
    sid = songs[0]["id"]
    with qtbot.waitSignal(s.queue_changed, timeout=3000):
        code, _ = _call(base + "/api/queue" + k, {"song_id": sid, "singer": "Zia\x00 Rosa" + "x" * 80})
    assert code == 200
    q = lib.queue_list()
    assert len(q) == 1 and q[0].singer.startswith("Zia") and len(q[0].singer) <= 30
    assert _call(base + "/api/queue" + k, {"song_id": sid, "singer": "Di nuovo"})[0] == 429  # troppo presto
    assert _call(base + "/api/queue" + k, {"song_id": 99999, "singer": "x"})[0] in (404, 429)
    assert _call(base + "/api/queue" + k, {"song_id": "abc"})[0] == 400
    code, body = _call(base + "/api/queue" + k)
    assert json.loads(body)["queue"][0]["title"]


class Tube:
    def search(self, q, limit=8):
        if q == "rotto":
            raise DownloadError("Nessuna connessione")
        return [SearchResult("Mina - Città vuota (Karaoke)", 200, "Basi", "https://youtu.be/abcdefghijk")] if q.endswith(" karaoke") else [
            SearchResult("Mina - Città vuota", 190, "Mina", "https://youtu.be/bbbbbbbbbbb"),
            SearchResult("Mina, il concerto intero", 7000, "Mina", "https://youtu.be/ccccccccccc"),
            SearchResult("Mina in diretta", 0, "Mina", "https://youtu.be/ddddddddddd")]


def test_phone_asks_the_pc_to_download(srv, qtbot, monkeypatch):
    from karaoke.web import guest_server as mod
    monkeypatch.setattr(mod, "MIN_SECONDS_BETWEEN_ADDS", 0)
    s, _lib = srv
    base, k, coming = f"http://127.0.0.1:{s.port}", f"?k={s.token}", []
    s.coming = lambda phone: coming
    assert _call(base + "/api/online" + k + "&q=mina")[0] == 400  # senza downloader
    s.downloader = Tube()
    code, body = _call(base + "/api/online" + k + "&q=mina")
    found = json.loads(body)["found"]
    assert code == 200 and [(x["karaoke"], x["artist"], x["title"]) for x in found] == [(True, "Mina", "Città vuota"), (False, "Mina", "Città vuota")]
    assert _call(base + "/api/online?k=sbagliato&q=mina")[0] == 403
    code, body = _call(base + "/api/online" + k + "&q=rotto")
    assert code == 502 and "connessione" in json.loads(body)["error"]

    good = {"id": found[0]["id"], "artist": "Mina", "title": "Città vuota", "singer": "Teo"}
    with qtbot.waitSignal(s.wanted, timeout=3000) as got:
        assert _call(base + "/api/download" + k, good)[0] == 200
    assert got.args[0].url == "https://youtu.be/abcdefghijk" and got.args[1:] == ["Mina", "Città vuota", "Teo", "127.0.0.1"]
    # solo i risultati di una ricerca: un indirizzo scritto a mano non passa
    assert _call(base + "/api/download" + k, {**good, "id": "https://example.com/x"})[0] == 404
    assert _call(base + "/api/download" + k, {**good, "singer": ""})[0] == 400
    assert _call(base + "/api/download" + k, {"title": "x", "singer": "y"})[0] == 400
    assert _call(base + "/api/download?k=no", good)[0] == 403
    coming += [{"state": "running", "mine": True}, {"state": "error", "mine": True}]
    assert _call(base + "/api/download" + k, good)[0] == 200  # quella fallita non conta
    coming.append({"state": "queued", "mine": True})
    assert _call(base + "/api/download" + k, good)[0] == 409  # due per telefono
    coming[:] = [{"state": "queued", "mine": False}] * 10
    assert _call(base + "/api/download" + k, good)[0] == 409  # dieci in tutto
    with qtbot.waitSignal(s.unwanted, timeout=3000) as got:
        assert _call(base + "/api/cancel" + k, {"id": 7})[0] == 200
    assert got.args == [7, "127.0.0.1"]
    assert _call(base + "/api/cancel" + k, {"id": "x"})[0] == 400


def test_clean_name():
    assert clean_name("  A\nB\x07 ") == "AB"
    assert len(clean_name("y" * 100)) == 30
