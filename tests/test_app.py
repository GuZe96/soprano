import sys
import threading

import pytest

from karaoke import app
from karaoke.config import Settings


def test_library_on_a_missing_disk_can_be_retried_or_moved(tmp_path):
    blocked = tmp_path / "disco"
    blocked.write_bytes(b"")  # un file al posto della cartella: come un disco che non c'è
    s, asked = Settings(library_dir=str(blocked / "Karaoke")), []

    def ask(root, error):
        asked.append((root, str(error)))
        return "" if len(asked) == 1 else str(tmp_path / "altra")
    lib = app.open_library(s, tmp_path / "c.json", ask)
    assert lib.root == tmp_path / "altra" and len(asked) == 2 and asked[0][0] == blocked / "Karaoke" and asked[0][1]
    assert Settings.load(tmp_path / "c.json").library_dir == str(tmp_path / "altra")
    lib.close()
    assert app.open_library(Settings(library_dir=str(blocked / "x")), tmp_path / "c.json", lambda *_: None) is None


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_errors_end_up_in_a_file(tmp_path, monkeypatch):
    log = tmp_path / "nuova" / "errori.txt"
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    app.log_errors(log)
    try:
        raise ValueError("primo")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    t = threading.Thread(target=lambda: 1 / 0)
    t.start()
    t.join()
    text = log.read_text(encoding="utf-8")
    assert "ValueError: primo" in text and "ZeroDivisionError" in text and "test_app.py" in text
    log.write_text("x" * (app.MAX_LOG + 1), encoding="utf-8")
    sys.excepthook(ValueError, ValueError("dopo"), None)
    assert "dopo" not in log.read_text(encoding="utf-8")  # un errore che si ripete non riempie il disco
    app.log_errors(log)
    assert not log.exists()  # al prossimo avvio si ricomincia
