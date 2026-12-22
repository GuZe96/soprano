"""Una funzione lenta fuori dall'interfaccia."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from karaoke.downloads.ytdlp_backend import DownloadError


class Task(QObject):
    """Esegue una funzione lenta fuori dall'interfaccia. Non è un QThread: distrutto mentre gira, alla chiusura del
    programma, lo farebbe finire in errore."""
    result = Signal(object, str)  # valore, errore

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self._job = threading.Thread(target=self._run, name="task", daemon=True)

    def start(self) -> None:
        self._job.start()

    def wait(self, seconds: float) -> None:
        self._job.join(seconds)

    def _run(self) -> None:
        try:
            out = self.fn(), ""
        except DownloadError as e:
            out = None, str(e)
        except Exception as e:
            out = None, f"{e.__class__.__name__}: {e}"
        try:
            self.result.emit(*out)
        except RuntimeError:  # il programma si sta chiudendo
            pass
