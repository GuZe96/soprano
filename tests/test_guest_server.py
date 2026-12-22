import json
import urllib.error
import urllib.request

import pytest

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
    assert text.index('id="q"') < text.index('id="queue"') < text.index('id="list"')  # sotto 60 brani la coda non la vedeva nessuno
    assert "Nessun brano trovato" in text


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


def test_clean_name():
    assert clean_name("  A\nB\x07 ") == "AB"
    assert len(clean_name("y" * 100)) == 30
