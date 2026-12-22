"""Browser interno per i siti di basi karaoke.

Accesso e pagamento li fa l'utente sul sito. Il profilo è «off the record»: nessuna password né cookie
viene salvato su disco. Dei file che il sito fa scaricare entrano in libreria solo quelli supportati
(video, audio, LRC, CDG, ZIP): tutto il resto (es. .exe) viene rifiutato.
"""
from __future__ import annotations

import shutil
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from karaoke.i18n import tr
from karaoke.importer.importer import ImportReport, import_paths
from karaoke.library.db import Library
from karaoke.lyrics.media import COMPANION_EXT
from karaoke.sites.sites import Site, download_allowed
from karaoke.ui.task import Task


class SiteBrowser(QDialog):
    imported = Signal(object)  # ImportReport
    gone = Signal()  # chiuso, con le importazioni finite: non serve più

    def __init__(self, library: Library, site: Site, query: str = "", parent=None):
        super().__init__(parent)
        from PySide6.QtWebEngineCore import QWebEngineProfile
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.library, self.site = library, site
        self.setWindowTitle(tr("{} — accedi e scarica qui", site.name))
        self.resize(1100, 760)
        self.tmp = Path(tempfile.mkdtemp(prefix="karaoke_dl_"))
        self._pending: dict[object, Path] = {}
        self._imports: list[Task] = []
        self._one = threading.Lock()  # un file alla volta: il .cdg si unisce al suo brano solo quando questo è entrato
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.back, self.home = QPushButton(tr("Indietro")), QPushButton(tr("Sito"))
        self.addr = QLineEdit()
        self.addr.setReadOnly(True)
        for w in (self.back, self.home, self.addr):
            bar.addWidget(w)
        lay.addLayout(bar)
        self.note = QLabel(tr("Accedi e paga sul sito se serve. Qui non viene salvata nessuna password. Dai pulsanti di download del sito i file vanno in libreria da soli."))
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.profile = QWebEngineProfile(self)  # senza nome = nulla su disco
        from PySide6.QtWebEngineCore import QWebEnginePage
        self.view = QWebEngineView()
        self.page = QWebEnginePage(self.profile, self.view)
        self.view.setPage(self.page)
        self.page.newWindowRequested.connect(lambda r: r.openIn(self.page))  # «accedi» e «paga» si aprono spesso in un'altra scheda
        lay.addWidget(self.view, 1)
        self.profile.downloadRequested.connect(self.on_download)
        self.view.urlChanged.connect(lambda u: self.addr.setText(u.toString()))
        self.back.clicked.connect(self.view.back)
        self.home.clicked.connect(lambda: self.view.setUrl(QUrl(site.url)))
        self.view.setUrl(QUrl(site.search_for(query) if query else site.url))

    def on_download(self, dl) -> None:
        name = dl.suggestedFileName()  # l'altro diventa «nome (1)» se nella cartella Download c'è già un file così
        if not download_allowed(name):
            dl.cancel()
            self.note.setText(tr("Rifiutato «{}»: non è un formato supportato (solo video, audio, LRC, CDG, ZIP).", name))
            return
        dl.setDownloadDirectory(str(self.tmp))
        dl.setDownloadFileName(name)
        self._pending[dl] = self.tmp / name
        dl.isFinishedChanged.connect(lambda d=dl: self._finished(d))
        dl.accept()
        self.note.setText(tr("Scarico «{}»…", name))

    def _finished(self, dl) -> None:
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as D
        path = self._pending.pop(dl, None)
        if path is None:
            return
        if dl.state() != D.DownloadState.DownloadCompleted:
            self.note.setText(tr("Download di «{}» non riuscito.", path.name))
            return
        self.note.setText(tr("Importo «{}»…", path.name))

        def work():
            with self._one:
                rep = import_paths(self.library, [path])
                if rep.imported or rep.attached:  # entrato: un .cdg scaricato dopo va al brano in libreria
                    path.unlink(missing_ok=True)
                return rep

        def done(rep, err):
            self._imports.remove(task)
            rep = rep or ImportReport(errors=[err])
            if path.suffix.lower() in COMPANION_EXT and not rep.attached and not rep.errors:
                self.note.setText(tr("«{}» tenuto da parte: entra in libreria quando scarichi qui il suo brano.", path.name))
            else:
                self.note.setText(f"«{path.name}»: {rep.summary()}")
            self.imported.emit(rep)
            self._free()
        task = Task(work)
        self._imports.append(task)
        task.result.connect(done)
        task.start()

    def done(self, r: int) -> None:
        super().done(r)
        self._free()

    def _free(self) -> None:
        """Chiuso e senza importazioni in corso: si butta via tutto, altrimenti la pagina nascosta continuerebbe a girare e a suonare."""
        if self.isVisible() or self._imports:
            return
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.page.deleteLater()  # prima la pagina, poi il profilo che usa
        self.deleteLater()
        self.gone.emit()

    def finish(self, seconds: float) -> None:
        """Il programma si chiude: il file che sta entrando in libreria si lascia finire."""
        self.blockSignals(True)
        self.close()
        for t in self._imports:
            t.wait(seconds)
        shutil.rmtree(self.tmp, ignore_errors=True)
