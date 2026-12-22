"""Il browser dei siti di basi, con un sito finto su questo PC: finestre nuove, file che entrano in libreria, chiusura."""
import http.server
import os
import threading

import pytest

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --mute-audio")
pytest.importorskip("PySide6.QtWebEngineWidgets")

from karaoke.config import Settings  # noqa: E402
from karaoke.jobs.download_manager import DownloadManager  # noqa: E402
from karaoke.library.db import Library  # noqa: E402
from karaoke.sites.sites import Site  # noqa: E402
from karaoke.ui.downloads_tab import DownloadsTab  # noqa: E402

PAGE = b"""<a id=new href="/due" target="_blank">accedi</a><a id=mp3 href="/f/Mina%20-%20Volare.mp3" download>base</a>
<a id=cdg href="/f/Mina%20-%20Volare.cdg" download>grafica</a><a id=exe href="/f/setup.exe" download>programma</a>"""


@pytest.fixture
def site():
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_GET(self):
            file = self.path.startswith("/f/")
            body = self.path.encode() * 50 if file else PAGE
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream" if file else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/"
    yield Site("Prova", url, url + "?q={titolo}")
    srv.shutdown()
    srv.server_close()


def test_files_of_a_site_go_into_the_library(qtbot, tmp_path, site):
    lib = Library(tmp_path / "lib")
    settings = Settings(sites=[{"name": site.name, "url": site.url, "search_url": site.search_url}])
    tab = DownloadsTab(lib, None, DownloadManager(lib, None), settings)
    qtbot.addWidget(tab)
    tab.open_site()
    b, = tab.browsers
    with qtbot.waitSignal(b.page.loadFinished, timeout=30000):
        pass

    def click(what):
        b.page.runJavaScript(f"document.getElementById('{what}').click()")
    click("exe")
    qtbot.waitUntil(lambda: "Rifiutato" in b.note.text(), timeout=10000)
    click("cdg")  # la grafica arriva prima del brano: resta da parte ed entra con lui
    qtbot.waitUntil(lambda: "tenuto da parte" in b.note.text(), timeout=10000)
    assert lib.count() == 0
    with qtbot.waitSignal(tab.files_imported, timeout=10000):
        click("mp3")
    song, = lib.search()
    assert (song.artist, song.title, song.kind) == ("Mina", "Volare", "cdg") and "1 importati" in b.note.text()
    lib.media_path(song).with_suffix(".cdg").unlink()  # e se arriva dopo va al brano che è già in libreria
    lib.set_kind(song.id, "audio")
    with qtbot.waitSignal(tab.files_imported, timeout=10000) as got:
        click("cdg")
    assert got.args[0].attached == [song.id] and lib.get(song.id).kind == "cdg"
    click("new")
    qtbot.waitUntil(lambda: b.view.url().path() == "/due", timeout=10000)
    tmp = b.tmp
    with qtbot.waitSignal(b.destroyed, timeout=10000):
        b.close()
    assert not tab.browsers and not tmp.exists()
    lib.close()
