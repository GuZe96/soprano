"""La pagina «online»: risultati di YouTube (versione karaoke e originale insieme), scaricamenti, siti di basi. Si cerca dalla
casella dei brani. Da qui passano anche i download chiesti dai telefoni."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QProgressBar, QPushButton, QVBoxLayout, QWidget)

from karaoke.i18n import tr
from karaoke.downloads.ytdlp_backend import (NOT_ORIGINAL, Downloader, SearchResult, find_versions, is_youtube_url,
                                             thumb_url, update_downloader)
from karaoke.importer.importer import guess_names
from karaoke.jobs.download_manager import DownloadManager
from karaoke.library import covers
from karaoke.library.db import DONE, ERROR, QUEUED, RUNNING, TODO, Library, make_key
from karaoke.lyrics import lrclib
from karaoke.lyrics.media import duration
from karaoke.sites.sites import Site, sites_from_settings, sites_to_settings, validate_site
from karaoke.ui.task import Task

HEIGHT = 1080  # il video si scarica alla migliore qualità fino a questa
STATUS_TEXT = {TODO: "non scaricato", QUEUED: "in coda", RUNNING: "in corso", DONE: "pronto", ERROR: "errore"}
LEGAL = ("Scarica solo ciò che hai il diritto di avere: i termini di YouTube vietano i download non autorizzati. "
         "Per le basi dei siti karaoke accedi e paga tu sul sito.")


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
    ready_for = Signal(int, str)  # id del brano, nome di chi l'ha chiesto dal telefono: si può mettere in coda
    back = Signal()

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
        self._phone: dict[int, list[tuple[str, str]]] = {}  # chieste dai telefoni: chi la canta, indirizzo del telefono
        self._own: set[int] = set()  # chiesti dal PC: un telefono non li può fermare
        self.text = ""  # quello che si è cercato
        self._found: dict[str, list] = {"karaoke": [], "original": []}
        self._thumbs: dict[str, bytes] = {}
        self._seq = 0
        self.sites = sites_from_settings(settings.sites)
        self.browsers: list = []  # aperti, o con un'importazione ancora in corso
        v = QVBoxLayout(self)
        v.setSpacing(10)

        row = QHBoxLayout()
        self.back_btn = QPushButton(tr("Torna ai brani"))
        self.head = QLabel(tr("Online"))
        self.head.setObjectName("heading")
        self.head.setMinimumWidth(1)
        self.show_label = QLabel(tr("Mostra:"))
        self.show_combo = QComboBox()
        self.show_combo.addItem(tr("Versione karaoke"), "karaoke")
        self.show_combo.addItem(tr("Originale"), "original")
        self.show_label.setBuddy(self.show_combo)
        row.setSpacing(12)
        row.addWidget(self.back_btn)
        row.addWidget(self.head, 1)
        row.addWidget(self.show_label)
        row.addWidget(self.show_combo)
        v.addLayout(row)
        self.results = EmptyList(tr("Scrivi un titolo in alto e premi Invio: qui scegli la versione da scaricare."))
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

        self.back_btn.clicked.connect(self.back)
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
    def find(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self.text = text
        self.head.setText(tr("Online"))
        link = is_youtube_url(text)
        if not link and "://" in text:
            self.say(tr("Il link non sembra di YouTube. Per gli altri siti usa «Cerca sul sito»."))
            return
        self._seq += 1
        seq = self._seq
        self.say(tr("Cerco…"))

        def work():
            found = find_versions(self.downloader, text)
            return found, _thumbs([r.url for rs in found.values() for r in rs])

        def done(res, err):
            if seq != self._seq:  # nel frattempo è partita un'altra ricerca
                return
            if err or res is None:
                self.say(err or tr("Ricerca non riuscita."))
                return
            self._found, self._thumbs = res
            if not link:
                self.head.setText(f"«{text}»")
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
        wid, why = self._add(result, dlg.artist.text().strip(), dlg.title.text().strip(), fmt)
        self._own.add(wid)
        self.say(tr("Non scaricato: {}.", why) if wid is None else tr("In coda: scarico un brano alla volta."))

    def _add(self, result: SearchResult, artist: str, title: str, fmt: str) -> tuple[int | None, str]:
        """Mette il video fra quelli da scaricare. Ritorna (id, "") oppure (None, motivo)."""
        wid, why = self.library.wish_add(title, artist, result.url)
        if wid is None:  # una voce rimasta da prima si riusa, a meno che stia già scaricando
            old = self._listed(artist, title)
            if old is None or self.library.has_key(old.key) or old.status in (QUEUED, RUNNING):
                return None, why
            wid = old.id
            self.library.wish_set(wid, url=result.url, status=TODO, message="", title=title, artist=artist)
        self.library.wish_set(wid, fmt=fmt, height=HEIGHT if fmt == "video" else 0)
        self._session.add(wid)
        self._originals.discard(wid)
        if not NOT_ORIGINAL.search(result.title):  # le versioni karaoke hanno già le parole nel video
            self._originals.add(wid)
        self.manager.enqueue([wid])
        return wid, ""

    def _listed(self, artist: str, title: str):
        key = make_key(artist, title)
        return next((w for w in self.library.wish_list() if w.key == key), None)

    def _imported(self, wid: int, song_id: int) -> None:
        self.library_changed.emit()
        song = self.library.get(song_id)
        if song is None:
            return
        if wid not in self._originals:
            self._hand_over(wid, song_id)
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
            self._hand_over(wid, song.id)  # solo adesso, così se tocca subito a lui il testo c'è già
        self._run(work, done)

    # ------------------------------------------------------------------ chieste dai telefoni
    def from_phone(self, result: SearchResult, artist: str, title: str, singer: str, phone: str) -> None:
        """Il PC scarica, poi il brano va in coda a nome di chi l'ha chiesto."""
        if song := self.library.find(artist, title):
            self.ready_for.emit(song.id, singer)
            return
        wid, why = self._add(result, artist, title, "video")
        if wid is None and (old := self._listed(artist, title)):  # la sta già scaricando qualcun altro
            wid = old.id
        if wid is None:
            self.say(tr("Non scaricato: {}.", why))
            return
        self._phone.setdefault(wid, []).append((singer, phone))
        self.log.emit(tr("Dal cellulare: {} ha chiesto {}", singer or "—", f"{artist} - {title}" if artist else title))

    def coming(self, phone: str) -> list[dict]:
        """Le canzoni chieste dai telefoni e non ancora arrivate, per la loro pagina (chiamato dal thread del server)."""
        out = []
        for w in self.library.wish_list():
            asked = self._phone.get(w.id)
            if asked:
                out.append({"id": w.id, "title": w.title, "artist": w.artist, "singer": ", ".join(s for s, _ in asked),
                            "state": w.status, "note": tr(w.message) if w.status == ERROR else "",
                            "done": int(100 * self._progress.get(w.id, (0.0, ""))[0]) if w.status == RUNNING else 0,
                            "mine": any(who == phone for _, who in asked)})
        return out

    def give_up(self, wid: int, phone: str) -> None:
        """Dal telefono: non la vuole più. Si smette di scaricare solo se non la aspetta nessun altro."""
        asked = self._phone.get(wid, [])
        left = [a for a in asked if a[1] != phone]
        if len(left) == len(asked):
            return
        self._phone[wid] = left
        if not left:
            del self._phone[wid]
            if wid not in self._own:
                self.manager.cancel(wid)

    def _hand_over(self, wid: int, song_id: int) -> None:
        for singer, _phone in self._phone.pop(wid, []):
            self.ready_for.emit(song_id, singer)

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
        try:
            from karaoke.ui.site_browser import SiteBrowser
            browser = SiteBrowser(self.library, site, "" if is_youtube_url(self.text) else self.text, self)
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
