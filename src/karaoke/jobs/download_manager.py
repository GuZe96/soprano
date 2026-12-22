"""Gestore dei download: un brano alla volta, con pausa, annulla e riprova.

Per ogni voce della lista «Da scaricare»: scarica da YouTube -> rinomina «Artista - Titolo» -> importa in libreria.
"""
from __future__ import annotations

import shutil
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from karaoke.i18n import tr
from karaoke.downloads.ytdlp_backend import Cancelled, DownloadError, Downloader, friendly_error
from karaoke.importer.importer import import_paths
from karaoke.library.db import DONE, ERROR, QUEUED, RUNNING, TODO, Library

_BAD = '<>:"/\\|?*'


def _clean(s: str) -> str:
    return "".join(c for c in s if c not in _BAD and ord(c) >= 32).strip(" .") or "brano"


class DownloadManager(QObject):
    changed = Signal()  # la lista è cambiata: ricarica
    progress = Signal(int, float, str)  # id voce, 0..1, testo
    event = Signal(str)  # riga per il pannello attività
    imported = Signal(int, int)  # id voce, id brano in libreria
    finished_all = Signal()  # la coda è vuota

    def __init__(self, library: Library, downloader: Downloader, work_dir: Path | None = None):
        super().__init__()
        self.library, self.downloader = library, downloader
        self.work_dir = work_dir or (library.root / "_download")
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._paused = False
        self._cancel_current = False
        self.current_id: int | None = None

    # ---------- comandi (thread dell'interfaccia) ----------
    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def enqueue(self, ids: list[int]) -> list[int]:
        """Mette in coda le voci che hanno una fonte. Ritorna gli id senza fonte (non accodati)."""
        missing = []
        for i in ids:
            w = self.library.wish_get(i)
            if w is None or w.status in (RUNNING, QUEUED, DONE):
                continue
            if not w.url:
                missing.append(i)
                continue
            self.library.wish_set(i, status=QUEUED, message="")
        self.changed.emit()
        self._paused = False
        self._ensure_running()
        return missing

    def pause(self) -> None:
        """Ferma il brano in corso (il file parziale resta) e non ne parte un altro (si usa alla chiusura)."""
        self._paused = True
        self._cancel_current = True

    def cancel(self, wid: int | None = None) -> None:
        """Annulla un brano (o tutta la coda se wid è None): tornano «da scaricare»."""
        ids = [wid] if wid is not None else [w.id for w in self.library.wish_list()
                                              if w.status in (QUEUED, RUNNING)]
        for i in ids:
            w = self.library.wish_get(i)
            if w is None:
                continue
            if w.status == RUNNING and self.current_id == i:
                self._cancel_current = True
                self._discard = True
            elif w.status == QUEUED:
                self.library.wish_set(i, status=TODO, message="annullato")
        self.changed.emit()

    def retry(self, wid: int) -> None:
        w = self.library.wish_get(wid)
        if w and w.status == ERROR and w.url:
            self.library.wish_set(wid, status=QUEUED, message="")
            self.changed.emit()
            self._paused = False
            self._ensure_running()

    # ---------- esecuzione ----------
    _discard = False

    def _ensure_running(self) -> None:
        with self._lock:
            if self.busy:
                return
            self._thread = threading.Thread(target=self._loop, name="downloads", daemon=True)
            self._thread.start()

    def _next(self):
        for w in self.library.wish_list():
            if w.status == QUEUED:
                return w
        return None

    def _loop(self) -> None:
        while True:
            with self._lock:
                w = None if self._paused else self._next()
                if w is None:
                    self._thread = None  # chi accoda da adesso deve avviarne uno nuovo
                    break
            self._run_one(w)
        if not self._paused:
            self.finished_all.emit()

    def wait(self, timeout: float | None = None) -> None:
        t = self._thread
        if t:
            t.join(timeout)

    def _run_one(self, w) -> None:
        self.current_id = w.id
        self._cancel_current = False
        self._discard = False
        self.library.wish_set(w.id, status=RUNNING, message="")
        self.changed.emit()
        self.event.emit(tr("Scarico: {}", w.label))
        job_dir = self.work_dir / str(w.id)
        base = _clean(w.label)
        try:
            file = self.downloader.download(
                w.url, job_dir, base, lambda f, t: self.progress.emit(w.id, f, t), lambda: self._cancel_current,
                fmt=w.fmt, height=w.height)
            if self._cancel_current:  # annullato (o programma chiuso) proprio mentre finiva
                raise Cancelled()
            self.progress.emit(w.id, 1.0, tr("importo in libreria…"))
            final = job_dir / f"{base}{file.suffix}"
            if file != final:
                file.rename(final)
            rep = import_paths(self.library, [final])
            if rep.imported:
                sid = rep.imported[0]
                # titolo e artista scelti nella lista, non quelli del video
                self.library.update_song(sid, w.title, w.artist, "", "")
                self.library.wish_set(w.id, status=DONE, message="", song_id=sid)
                self.event.emit(tr("Pronto: {}", w.label))
                self.imported.emit(w.id, sid)
            elif rep.duplicates:
                self.library.wish_set(w.id, status=DONE, message=tr("già in libreria"))
                self.event.emit(tr("Già in libreria: {}", w.label))
            else:
                raise DownloadError((rep.errors or rep.skipped or [tr("file non importabile")])[0])
            shutil.rmtree(job_dir, ignore_errors=True)
        except Cancelled:
            if self._discard:
                shutil.rmtree(job_dir, ignore_errors=True)
                self.library.wish_set(w.id, status=TODO, message="annullato")
                self.event.emit(tr("Annullato: {}", w.label))
            else:  # pausa: il parziale resta e il brano torna in coda
                self.library.wish_set(w.id, status=QUEUED, message=tr("in pausa"))
                self.event.emit(tr("In pausa: {}", w.label))
        except DownloadError as e:
            self.library.wish_set(w.id, status=ERROR, message=str(e))
            self.event.emit(tr("Errore: {}: {}", w.label, e))
        except Exception as e:  # nessun errore deve fermare la coda
            msg = friendly_error(e)
            self.library.wish_set(w.id, status=ERROR, message=msg)
            self.event.emit(tr("Errore: {}: {}", w.label, msg))
        finally:
            self.current_id = None
            self.changed.emit()
