"""Scheda «Download»: cerca su YouTube (versione karaoke e originale insieme), scegli, scarica."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QProgressBar, QPushButton, QVBoxLayout, QWidget)

from karaoke.i18n import tr
from karaoke.downloads.ytdlp_backend import (DownloadError, Downloader, SearchResult, is_youtube_url,
                                             update_downloader)
from karaoke.importer.importer import parse_name
from karaoke.jobs.download_manager import DownloadManager
from karaoke.library import covers
from karaoke.library.db import DONE, ERROR, QUEUED, RUNNING, TODO, Library, make_key
from karaoke.lyrics import lrclib
from karaoke.lyrics.media import duration
from karaoke.sites.sites import Site, sites_from_settings, sites_to_settings, validate_site
from karaoke.ui.task import Task

HEIGHT = 1080  # il video si scarica alla migliore qualità fino a questa
STATUS_TEXT = {TODO: "non scaricato", QUEUED: "in coda", RUNNING: "in corso", DONE: "pronto", ERROR: "errore"}
NOT_ORIGINAL = re.compile(r"karaoke|instrumental|strumentale|backing track", re.I)
_NOISE = re.compile(r"\s*[\(\[][^)\]]*(karaoke|instrumental|official|video|lyrics|testo|audio|remaster|hd|4k)[^)\]]*[\)\]]"
                    r"|\s*\|.*$|\b(karaoke( version)?|official (music )?video)\b", re.I)
LEGAL = ("Scarica solo ciò che hai il diritto di avere: i termini di YouTube vietano i download non autorizzati. "
         "Per le basi dei siti karaoke accedi e paga tu sul sito.")


def guess_names(video_title: str) -> tuple[str, str]:
    """(artista, titolo) dal nome del video, senza «(Karaoke Version)» e simili. Si controllano prima di scaricare."""
    clean = _NOISE.sub("", video_title).strip(" -–—_:")
    return parse_name(clean.replace(" – ", " - ").replace(" — ", " - ") or video_title)


def thumb_url(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{6,})", url)
    return f"https://i.ytimg.com/vi/{m.group(1)}/mqdefault.jpg" if m else ""


def _thumbs(urls: list[str]) -> dict[str, bytes]:
    def one(url):
        try:
            return url, covers.download(thumb_url(url)) if thumb_url(url) else b""
        except OSError:
            return url, b""
    with ThreadPoolExecutor(8) as pool:
        return dict(pool.map(one, urls))


class AddSiteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Aggiungi sito"))
        f = QFormLayout(self)
        self.name, self.url, self.search = QLineEdit(), QLineEdit("https://"), QLineEdit("https://")
        self.search.setPlaceholderText("https://sito.it/cerca?q={titolo}")
        f.addRow(tr("Nome"), self.name)
        f.addRow(tr("Indirizzo del sito"), self.url)
        f.addRow(tr("Indirizzo di ricerca (con {titolo})"), self.search)
        self.err = QLabel("")
        f.addRow(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _ok(self) -> None:
        msg = validate_site(self.name.text(), self.url.text(), self.search.text())
        if msg:
            self.err.setText(msg)
        else:
            self.accept()

    def site(self) -> Site:
        return Site(self.name.text().strip(), self.url.text().strip(), self.search.text().strip())


class ConfirmDialog(QDialog):
    """Artista e titolo con cui il brano entra in libreria."""

    def __init__(self, artist: str, title: str, fmt: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Scarica video (MP4)") if fmt == "video" else tr("Scarica solo audio (MP3)"))
        self.setMinimumWidth(420)
        f = QFormLayout(self)
        self.artist, self.title = QLineEdit(artist), QLineEdit(title)
        f.addRow(tr("Artista"), self.artist)
        f.addRow(tr("Titolo"), self.title)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok = bb.button(QDialogButtonBox.Ok)
        ok.setText(tr("Scarica"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Annulla"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.title.textChanged.connect(lambda t: ok.setEnabled(bool(t.strip())))
        ok.setEnabled(bool(title.strip()))


class EmptyList(QListWidget):
    """Elenco che, da vuoto, dice cosa ci comparirà."""

    def __init__(self, hint: str):
        super().__init__()
        self._hint = hint
        self.setSelectionMode(QListWidget.NoSelection)

    def hint(self) -> str:
        return self._hint

    def set_hint(self, hint: str) -> None:
        self._hint = hint
        self.viewport().update()

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if not self.count():
            p = QPainter(self.viewport())
            p.setPen(self.palette().color(QPalette.Text))
            p.drawText(self.viewport().rect(), Qt.AlignCenter | Qt.TextWordWrap, self._hint)


class ResultRow(QWidget):
    chosen = Signal(str)  # «video» o «mp3»

    def __init__(self, result: SearchResult, thumb: bytes):
        super().__init__()
        self.result = result
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(12)
        pic = QLabel()
        pic.setFixedSize(112, 63)
        pm = QPixmap()
        if thumb and pm.loadFromData(thumb):
            pic.setPixmap(pm.scaled(pic.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        h.addWidget(pic)
        text = QVBoxLayout()
        name, sub = QLabel(result.title), QLabel(f"{result.channel}  ·  {result.duration_text}")
        sub.setObjectName("muted")
        for w in (name, sub):
            w.setMinimumWidth(1)  # un titolo lungo si taglia, non spinge via i pulsanti
            text.addWidget(w)
        name.setToolTip(result.title)
        h.addLayout(text, 1)
        self.video_btn, self.mp3_btn = QPushButton("Video"), QPushButton("MP3")
        for b, fmt in ((self.video_btn, "video"), (self.mp3_btn, "mp3")):
            b.setAccessibleName(tr("Scarica {}: {}", b.text(), result.title))
            b.clicked.connect(lambda _c=False, f=fmt: self.chosen.emit(f))
            h.addWidget(b)


class DownloadRow(QWidget):
    def __init__(self, item, note: str, fraction: float, cancel, retry, remove):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 4, 8, 4)
        h.setSpacing(10)
        name = QLabel(item.label)
        name.setMinimumWidth(1)
        h.addWidget(name, 2)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(int(fraction * 100))
        self.bar.setVisible(item.status == RUNNING)
        h.addWidget(self.bar, 1)
        self.state = QLabel(note)
        self.state.setObjectName("muted")
        self.state.setMinimumWidth(1)
        self.state.setToolTip(note)
        h.addWidget(self.state, 2)
        self.buttons: dict[str, QPushButton] = {}
        active = item.status in (QUEUED, RUNNING)
        todo = () if item.status == DONE else ((tr("Annulla"), cancel),) if active else ((tr("Riprova"), retry), (tr("Togli"), remove))
        for text, fn in todo:
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, f=fn, i=item.id: f(i))
            self.buttons[text] = b
            h.addWidget(b)


class DownloadsTab(QWidget):
    log = Signal(str)
    library_changed = Signal()
    lyrics_saved = Signal(int)  # id del brano: ha un testo con i tempi di riga
    files_imported = Signal(object)  # ImportReport dei file scaricati da un sito

    def __init__(self, library: Library, downloader: Downloader, manager: DownloadManager, settings,
                 config_path=None, parent=None):
        super().__init__(parent)
        self.library, self.downloader, self.manager = library, downloader, manager
        self.settings, self._config_path = settings, config_path
        self._tasks: list[Task] = []
        self._progress: dict[int, tuple[float, str]] = {}
        self._rows: dict[int, DownloadRow] = {}
        self._session: set[int] = set()  # scaricati adesso: restano visibili come «pronto»
        self._originals: set[int] = set()  # versioni originali: a fine download si cerca il testo
        self._found: dict[str, list] = {"karaoke": [], "original": []}
        self._thumbs: dict[str, bytes] = {}
        self._seq = 0
        self.sites = sites_from_settings(settings.sites)
        self.browsers: list = []  # aperti, o con un'importazione ancora in corso
        v = QVBoxLayout(self)
        v.setSpacing(10)

        top = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setObjectName("bigsearch")
        self.query.setMinimumHeight(48)
        self.query.setPlaceholderText(tr("Cerca un brano o incolla un link di YouTube"))
        self.go_btn = QPushButton(tr("Cerca"))
        self.go_btn.setObjectName("primary")
        self.go_btn.setMinimumHeight(48)
        top.addWidget(self.query, 1)
        top.addWidget(self.go_btn)
        v.addLayout(top)

        row = QHBoxLayout()
        self.show_label = QLabel(tr("Mostra:"))
        self.show_combo = QComboBox()
        self.show_combo.addItem(tr("Versione karaoke"), "karaoke")
        self.show_combo.addItem(tr("Originale"), "original")
        self.show_label.setBuddy(self.show_combo)
        row.addWidget(self.show_label)
        row.addWidget(self.show_combo)
        row.addStretch(1)
        v.addLayout(row)
        self.results = EmptyList(tr("Scrivi un titolo e premi Cerca: qui scegli la versione da scaricare."))
        v.addWidget(self.results, 3)

        h = QLabel(tr("In scaricamento"))
        h.setObjectName("heading")
        v.addWidget(h)
        self.downloads = EmptyList(tr("Nessun brano in scaricamento."))
        v.addWidget(self.downloads, 2)

        foot = QHBoxLayout()
        self.site_combo = QComboBox()
        self.site_btn = QPushButton(tr("Cerca sul sito"))
        self.add_site_btn = QPushButton(tr("Aggiungi sito…"))
        self.update_btn = QPushButton(tr("Aggiorna downloader"))
        for w in (QLabel(tr("Siti karaoke:")), self.site_combo, self.site_btn, self.add_site_btn):
            foot.addWidget(w)
        foot.addStretch(1)
        foot.addWidget(self.update_btn)
        v.addLayout(foot)
        self.msg = QLabel(tr(LEGAL))
        self.msg.setObjectName("muted")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)

        self.go_btn.clicked.connect(self.search)
        self.query.returnPressed.connect(self.search)
        self.show_combo.currentIndexChanged.connect(lambda *_: self._fill_results())
        self.site_btn.clicked.connect(self.open_site)
        self.add_site_btn.clicked.connect(self.add_site)
        self.update_btn.clicked.connect(self.update_dl)
        self.manager.changed.connect(self.refresh)
        self.manager.progress.connect(self._on_progress)
        self.manager.event.connect(self.log)
        self.manager.imported.connect(self._imported)
        self._fill_sites()
        self.refresh()

    # ------------------------------------------------------------------ helpers
    def say(self, text: str) -> None:
        self.msg.setText(text)
        self.log.emit(text)

    def _run(self, fn, done) -> None:
        t = Task(fn)
        self._tasks.append(t)

        def finish(val, err):
            self._tasks.remove(t)
            done(val, err)
        t.result.connect(finish)
        t.start()

    # ------------------------------------------------------------------ ricerca
    def add_link(self, link: str) -> None:
        """Chiamato dalla casella di ricerca dei brani quando ci si incolla un link YouTube."""
        self.query.setText(link)
        self.search()

    def search(self) -> None:
        text = self.query.text().strip()
        if not text:
            return
        link = is_youtube_url(text)
        if not link and "://" in text:
            self.say(tr("Il link non sembra di YouTube. Per gli altri siti usa «Cerca sul sito»."))
            return
        self._seq += 1
        seq = self._seq
        self.say(tr("Cerco…"))

        def work():
            if link:
                found = {"karaoke": [self.downloader.info(text)], "original": []}
            else:
                with ThreadPoolExecutor(2) as pool:  # le due ricerche partono insieme
                    k = pool.submit(self.downloader.search, f"{text} karaoke")
                    o = pool.submit(self.downloader.search, text)
                    basi = k.result()  # YouTube ci mette anche video normali: se ci sono basi vere, solo quelle
                    found = {"karaoke": [r for r in basi if NOT_ORIGINAL.search(r.title)] or basi,
                             "original": [r for r in o.result() if not NOT_ORIGINAL.search(r.title)]}
            return found, _thumbs([r.url for rs in found.values() for r in rs])

        def done(res, err):
            if seq != self._seq:  # nel frattempo è partita un'altra ricerca
                return
            if err or res is None:
                self.say(err or tr("Ricerca non riuscita."))
                return
            self._found, self._thumbs = res
            self.show_label.setVisible(not link)
            self.show_combo.setVisible(not link)
            self.show_combo.setCurrentIndex(0)
            self._fill_results()
            self.msg.setText(tr(LEGAL) if any(self._found.values()) else tr("Nessun risultato."))
        self._run(work, done)

    def _fill_results(self) -> None:
        self.results.clear()
        for r in self._found[self.show_combo.currentData()]:
            w = ResultRow(r, self._thumbs.get(r.url, b""))
            w.chosen.connect(lambda fmt, res=r: self.download(res, fmt))
            it = QListWidgetItem()
            it.setSizeHint(QSize(0, max(w.sizeHint().height(), 93)))
            self.results.addItem(it)
            self.results.setItemWidget(it, w)

    # ------------------------------------------------------------------ download
    def download(self, result: SearchResult, fmt: str) -> None:
        artist, title = guess_names(result.title)
        dlg = ConfirmDialog(artist, title, fmt, self)
        if dlg.exec() != QDialog.Accepted:
            return
        artist, title = dlg.artist.text().strip(), dlg.title.text().strip()
        original = self.show_combo.currentData() == "original" and not is_youtube_url(self.query.text().strip())
        wid, why = self.library.wish_add(title, artist, result.url)
        if wid is None:  # una voce rimasta da prima si riusa, a meno che stia già scaricando
            key = make_key(artist, title)
            old = next((w for w in self.library.wish_list() if w.key == key), None)
            if old is None or self.library.has_key(key) or old.status in (QUEUED, RUNNING):
                self.say(tr("Non scaricato: {}.", why))
                return
            wid = old.id
            self.library.wish_set(wid, url=result.url, status=TODO, message="", title=title, artist=artist)
        self.library.wish_set(wid, fmt=fmt, height=HEIGHT if fmt == "video" else 0)
        self._session.add(wid)
        self._originals.discard(wid)
        if original:
            self._originals.add(wid)
        self.manager.enqueue([wid])
        self.say(tr("In coda: scarico un brano alla volta."))

    def _imported(self, wid: int, song_id: int) -> None:
        self.library_changed.emit()
        song = self.library.get(song_id)
        if wid not in self._originals or song is None:
            return

        def work():
            media = self.library.media_path(song)
            seconds = duration(media)
            for r in lrclib.versions(song.artist, song.title, seconds)[:1]:
                lrclib.save_for_song(media, r)
                return r.has_sync, lrclib.fits(r, seconds)
            return None

        def done(res, err):
            synced, fits = res or (None, True)
            if synced is None:
                self.say(err or tr("{}: testo non trovato. Clic destro sul brano, «Cerca testo…».", song.label))
            else:
                self.say(tr("{}: testo trovato.", song.label) if synced and fits else
                         tr("{}: testo trovato, ma di una versione di durata diversa. Se non va a tempo scegline un altro con "
                            "«Cerca testo…».", song.label) if synced else
                         tr("{}: testo senza tempi, serve «Sincronizza testo…».", song.label))
                self.library_changed.emit()
                if synced:
                    self.lyrics_saved.emit(song.id)
        self._run(work, done)

    def refresh(self) -> None:
        self.downloads.clear()
        self._rows.clear()
        for w in self.library.wish_list():
            if not w.url or (w.status == DONE and w.id not in self._session):
                continue
            fraction, progress = self._progress.get(w.id, (0.0, ""))
            note = progress if w.status == RUNNING and progress else tr(w.message) if w.message else tr(STATUS_TEXT.get(w.status, w.status))
            row = DownloadRow(w, note, fraction, self.manager.cancel, self.retry, self.remove)
            it = QListWidgetItem()
            it.setSizeHint(QSize(0, max(row.sizeHint().height(), 68)))
            self.downloads.addItem(it)
            self.downloads.setItemWidget(it, row)
            self._rows[w.id] = row

    def _on_progress(self, wid: int, fraction: float, text: str) -> None:
        self._progress[wid] = (fraction, text)
        row = self._rows.get(wid)
        if row:
            row.bar.setValue(int(fraction * 100))
            row.state.setText(text)

    def retry(self, wid: int) -> None:
        self._session.add(wid)
        self.manager.enqueue([wid])

    def remove(self, wid: int) -> None:
        self.library.wish_remove(wid)
        self.refresh()

    # ------------------------------------------------------------------ siti
    def _fill_sites(self) -> None:
        self.site_combo.clear()
        for s in self.sites:
            self.site_combo.addItem(s.name, s)

    def add_site(self) -> None:
        dlg = AddSiteDialog(self)
        if dlg.exec() == QDialog.Accepted:
            self.sites.append(dlg.site())
            self.settings.sites = sites_to_settings(self.sites)
            self.settings.save(self._config_path)
            self._fill_sites()
            self.site_combo.setCurrentIndex(self.site_combo.count() - 1)

    def open_site(self) -> None:
        site: Site | None = self.site_combo.currentData()
        if site is None:
            return
        query = self.query.text().strip()
        try:
            from karaoke.ui.site_browser import SiteBrowser
            browser = SiteBrowser(self.library, site, "" if is_youtube_url(query) else query, self)
        except Exception as e:  # WebEngine non disponibile
            self.say(tr("Browser interno non disponibile: {}", e))
            return
        self.browsers.append(browser)
        browser.gone.connect(lambda: self.browsers.remove(browser))
        browser.imported.connect(self.files_imported)
        browser.show()

    def close_browsers(self) -> None:
        for b in list(self.browsers):
            b.finish(60)

    def update_dl(self) -> None:
        self.say(tr("Aggiorno il downloader…"))
        self.update_btn.setEnabled(False)

        def done(text, err):
            self.update_btn.setEnabled(True)
            self.say(err or text)
        self._run(update_downloader, done)
