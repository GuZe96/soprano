"""Cerca in sottofondo quello che manca ai brani (copertine, testi), un brano alla volta."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, Signal

from karaoke.downloads.ytdlp_backend import DownloadError
from karaoke.i18n import tr
from karaoke.library import covers
from karaoke.lyrics import lrclib
from karaoke.lyrics.media import duration, find_lrc


class CoverFetcher(QObject):
    changed = Signal(int)  # salvata la copertina di questo brano
    finished = Signal(str)  # riepilogo
    pause = 3.0  # iTunes accetta circa 20 ricerche al minuto

    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library
        self._todo: list = []
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def fetch(self, songs) -> None:
        with self._lock:
            waiting = {s.id for s in self._todo}  # premuto due volte: non si ripete
            self._todo += [s for s in songs if s.id not in waiting]
            if self._todo and self._thread is None:
                self._thread = threading.Thread(target=self._loop, name=type(self).__name__, daemon=True)
                self._thread.start()

    def _find(self, song) -> bool:
        data = covers.find_cover(song.artist, song.title)
        return bool(data) and covers.save_cover(self.library.root / song.folder, data)

    def _summary(self, found: int, missing: int) -> str:
        return tr("Copertine: {} trovate, {} non trovate.", found, missing)

    def _loop(self) -> None:
        found = missing = 0
        error = ""
        while True:
            with self._lock:
                if not self._todo:
                    self._thread = None
                    break
                song = self._todo[0]
            if found + missing:
                time.sleep(self.pause)
            try:
                if self._find(song):
                    found += 1
                    self._emit(self.changed, song.id)
                else:
                    missing += 1
            except (OSError, DownloadError):
                error = " " + tr("Ricerca interrotta: nessuna connessione o servizio occupato, riprova più tardi.")
                with self._lock:
                    self._todo.clear()
                continue
            except Exception:  # risposta incomprensibile per questo brano: si passa al prossimo
                missing += 1
            with self._lock:
                self._todo = self._todo[1:]
        self._emit(self.finished, self._summary(found, missing) + error)

    def _emit(self, signal, *args) -> None:
        try:
            signal.emit(*args)
        except RuntimeError:  # finestra chiusa mentre si cercava
            with self._lock:
                self._todo.clear()


class LyricsFetcher(CoverFetcher):
    """Testi da LRCLIB. Solo quelli con i tempi e fatti per una versione lunga come la nostra: qui nessuno li controlla."""
    pause = 1.0

    def _find(self, song) -> bool:
        media = self.library.media_path(song)
        seconds = duration(media)
        for r in lrclib.versions(song.artist, song.title, seconds):
            if r.has_sync and lrclib.fits(r, seconds) and find_lrc(media) is None:  # intanto può averlo messo l'utente
                lrclib.save_for_song(media, r)
                return True
        return False

    def _summary(self, found: int, missing: int) -> str:
        return tr("Testi: {} trovati, {} non trovati.", found, missing)
