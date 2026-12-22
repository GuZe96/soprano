"""Console: brani, chi li canta, coda, riproduzione, importazione. I pezzi grandi hanno un file loro: song_list, who_bar,
queue_panel, mixer, downloads_tab."""
from __future__ import annotations

import ctypes
import math
import threading
import time

from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QSizePolicy,
                               QSlider, QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from karaoke.i18n import tr
from karaoke import __version__, i18n
from karaoke.ui import theme as themes

from karaoke.audio import devices
from karaoke.audio.mic_engine import Mic, MicEngine
from karaoke.config import Settings
from karaoke.importer.importer import ImportReport, import_paths
from karaoke.jobs.covers import CoverFetcher, LyricsFetcher
from karaoke.library import covers
from karaoke.library.db import QUEUED, RUNNING, Library, QueueItem, Song, artist_key, code_number, song_code
from karaoke.downloads.ytdlp_backend import Downloader, YtDlpDownloader, is_youtube_url
from karaoke.jobs.download_manager import DownloadManager
from karaoke.lyrics import lrclib
from karaoke.lyrics.media import classify, find_lrc
from karaoke.player.base import Player
from karaoke.jobs.processing import ProcessingManager, needs_word_times
from karaoke.ui.background import BackgroundRoot
from karaoke.ui.cover_dialog import CoverDialog
from karaoke.library.covers import norm
from karaoke.ui.looks import TAB_COLORS, initial, miniature
from karaoke.ui.delegates import CODE_ROLE, COVER_ROLE
from karaoke.ui.downloads_tab import DownloadsTab
from karaoke.ui.guest_dialog import GuestDialog
from karaoke.ui.branding import NAME, LogoWidget
from karaoke.ui.icons import icon
from karaoke.ui.karaoke_window import KaraokeWindow, screen_id
from karaoke.ui.mixer import Mixer
from karaoke.ui.queue_panel import QueuePanel
from karaoke.ui.song_bar import SongBar
from karaoke.ui.song_list import SongList
from karaoke.ui.task import Task
from karaoke.ui.volume_controls import VolumeControls
from karaoke.ui.who_bar import WhoBar
from karaoke.web.guest_server import GuestServer
from karaoke.ui.lyrics_view import CASES, Call, Label

FILTER = "*.mp4 *.mkv *.webm *.mp3 *.m4a *.flac *.wav"
IMPORT_FILTER = "*.mp4 *.mkv *.webm *.mp3 *.m4a *.flac *.wav *.lrc *.cdg *.zip"
HINT = "Doppio clic: in coda  ·  clic destro: altre azioni  ·  trascina qui i file"
SIMPLE_HINT = "Non trovi una canzone? Scrivi il titolo in alto: si può cercare su YouTube."
VIEWS = ("Completa", "Semplice")
MIC_NAMES = ("Microfono 1", "Microfono 2", "Microfono 3", "Microfono 4")
KIND_TAG = {"cdg": "CDG", "video": "video", "audio": "LRC"}
CALL_MS = 12000  # «Tocca a …»: quanto si aspetta chi deve arrivare al microfono
VOICE = 0.08  # livello del microfono da cui si capisce che ha cominciato
QUIET = 2.0  # appena chiamato non si ascolta: è ancora la voce di chi ha appena finito (s)
NEW_DAYS = 14
LISTEN = 6.0  # «Parlaci dentro»: quanto si aspetta una voce (s)


def _slider(value: int) -> QSlider:
    s = QSlider(Qt.Horizontal)
    s.setRange(0, 100)
    s.setValue(value)
    return s


class ImportWorker(QObject):
    progress = Signal(int, int, str)
    done = Signal(object)

    def __init__(self, library: Library, paths: list[str]):
        super().__init__()
        self.library, self.paths, self._cancel = library, paths, False
        self.job = threading.Thread(target=self._run, name="import", daemon=True)

    def cancel(self) -> None:
        self._cancel = True

    def _run(self) -> None:
        try:
            rep = import_paths(self.library, self.paths, self.progress.emit, lambda: self._cancel)
        except Exception as e:
            rep = ImportReport(errors=[str(e)])
        self.done.emit(rep)


class EditSongDialog(QDialog):
    def __init__(self, song: Song, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Modifica brano"))
        form = QFormLayout(self)
        self.title = QLineEdit(song.title)
        self.artist = QLineEdit(song.artist)
        self.genre = QLineEdit(song.genre)
        self.language = QLineEdit(song.language)
        for label, w in ((tr("Titolo"), self.title), (tr("Artista"), self.artist), (tr("Genere"), self.genre),
                         (tr("Lingua"), self.language)):
            form.addRow(label, w)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def values(self) -> tuple[str, str, str, str]:
        return (self.title.text().strip(), self.artist.text().strip(), self.genre.text().strip(),
                self.language.text().strip())


class LetterTabs(QWidget):
    """Le linguette colorate del Librone: una per ogni lettera presente."""
    chosen = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("plain")
        self.setFixedWidth(34)
        self._first: dict[str, int] = {}
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)

    def set_letters(self, first: dict[str, int]) -> None:
        """first: lettera -> riga del suo primo brano."""
        self.setVisible(bool(first))
        if first.keys() != self._first.keys():
            while self._lay.count():
                if w := self._lay.takeAt(0).widget():  # l'ultimo è lo spazio in fondo
                    w.deleteLater()
            for i, letter in enumerate(first):
                b = QPushButton(letter)
                b.setFocusPolicy(Qt.NoFocus)  # con la tastiera si scorre l'elenco
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
                b.setMaximumHeight(64)
                b.setStyleSheet("QPushButton { border: none; padding: 0; min-height: 0; color: #ffffff; background: %s; }"
                                "QPushButton:hover { background: #10131c; }" % TAB_COLORS[i % len(TAB_COLORS)])
                b.clicked.connect(lambda _c=False, x=letter: self.chosen.emit(self._first[x]))
                self._lay.addWidget(b, 1)
            self._lay.addStretch(0)
        self._first = dict(first)


def _mmss(sec: float) -> str:
    sec = int(max(sec, 0))
    return f"{sec // 60}:{sec % 60:02d}"


class Console(QMainWindow):
    import_finished = Signal(object)

    def __init__(self, player: Player, settings: Settings, library: Library,
                 window: KaraokeWindow | None = None, config_path=None,
                 enable_audio_devices: bool = True, interstitial_ms: int = CALL_MS,
                 downloader: Downloader | None = None, recognizer=None):
        super().__init__()
        self.setWindowTitle(NAME)
        self.resize(1180, 820)
        self.setMinimumSize(1020, 600)  # con lo schermo ingrandito da Windows l'altezza utile può essere di 640
        self.setAcceptDrops(True)
        self.player, self.settings, self.library = player, settings, library
        i18n.set_language(settings.language)
        self._config_path = config_path
        self.interstitial_ms = interstitial_ms
        self.karaoke = window or KaraokeWindow(player, settings.lyrics_delay_ms)
        self.mic: MicEngine | None = None
        self._mic_setup = None  # ingressi e uscita con cui è partito il motore dei microfoni
        self._ins: dict[str, tuple[int, int]] = {}  # microfoni collegati: nome -> (apparecchio, canale)
        self._outs: dict[str, int] = {}
        self._queue_mode = False  # sta suonando un brano preso dalla coda
        self.now = ""  # chi canta e cosa, o vuoto
        self._now_item: QueueItem | None = None  # brano della coda in corso
        self._pending: QueueItem | None = None  # brano annunciato in TV («Tocca a»), non ancora partito
        self._called = 0.0  # quando è stato annunciato
        self._voiced = 0  # da quanti controlli di fila si sente la voce
        self.pause_after = False  # finita questa canzone non si chiama il prossimo
        self.singers: list[str] = []  # i nomi di stasera, l'ultimo usato per primo
        self._wordless: dict[int, bool] = {}
        self._listener: devices.Listener | None = None
        self._worker: ImportWorker | None = None
        self._refreshing_queue = self._refreshing_songs = False
        self._awake = False  # abbiamo chiesto a Windows di non spegnere lo schermo
        self._listed = None  # ricerca, filtro e grafica dell'elenco che si vede adesso
        self.timing_dialog = None  # finché è aperto l'editor dei tempi, il lettore è suo
        self.updater = None
        self._update = ""  # versione pronta, ancora da proporre

        self.downloader = downloader or YtDlpDownloader()
        self.manager = DownloadManager(library, self.downloader)
        library.wish_reset_interrupted()
        self._real_ai = recognizer is None
        if recognizer is None:
            from karaoke.lyrics.whisper_backend import WhisperXBackend
            recognizer = WhisperXBackend()
        self.processing = ProcessingManager(library, recognizer)
        self.processing.event.connect(self.say)
        self.processing.step.connect(lambda _i, t: self.say(t))
        self.processing.finished.connect(lambda _i, ok, m: self.say(m if ok else tr("Errore: {}", m)))
        self.processing.changed.connect(self._library_changed)
        self._known_ids = {s.id for s in library.search()}  # la copertina si cerca da sola solo per i brani nuovi
        self.covers = CoverFetcher(library, self)
        self.covers.changed.connect(lambda *_: self.song_list.viewport().update())  # l'elenco è lo stesso, si ridisegna soltanto
        self.covers.finished.connect(lambda m: self.say(m))
        self.lyrics_finder = LyricsFetcher(library, self)
        self.lyrics_finder.changed.connect(lambda sid: (self._lyrics_changed(sid), self.processing.prepare(sid)))
        self.lyrics_finder.finished.connect(lambda m: self.say(m))

        self.guest = GuestServer(library)
        self.guest.queue_changed.connect(self._guest_added)
        self.guest.downloader = self.downloader
        self.root = root = BackgroundRoot()
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        top = QHBoxLayout()  # a sinistra i brani, a destra chi canta e la coda
        top.setSpacing(0)
        lay.addLayout(top, 1)

        self.mixer = Mixer(settings, MIC_NAMES, self)
        self.mixer.levels = lambda: self.mic.levels if self.mic is not None else ()
        self.mixer.listen.connect(self.listen_for)
        self.base_vol, self.reverb, self.mic_gate, self.mic_fb = self.mixer.music, self.mixer.reverb, self.mixer.gate, self.mixer.feedback
        self.mic_vols, self.mic_mutes, self.mic_ins = self.mixer.vols, self.mixer.mutes, self.mixer.inputs
        self.music_out, self.mic_out, self.mode, self.test_btn = self.mixer.music_out, self.mixer.mic_out, self.mixer.mode, self.mixer.test_btn
        self.pitch, self.speed, self.delay = self.mixer.pitch, self.mixer.speed, self.mixer.delay
        self.mic_status = self.mixer.note

        self.settings_tabs = self._build_settings()
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle(tr("Impostazioni"))
        self.settings_dialog.resize(760, 660)
        QVBoxLayout(self.settings_dialog).addWidget(self.settings_tabs)
        self.downloads = DownloadsTab(self.library, self.downloader, self.manager, self.settings, self._config_path)
        self.downloads.log.connect(self.say)
        self.downloads.library_changed.connect(self._library_changed)
        self.downloads.lyrics_saved.connect(self.processing.prepare)
        self.downloads.files_imported.connect(self._arrived)
        self.downloads.ready_for.connect(self._download_ready)
        self.guest.wanted.connect(self.downloads.from_phone)
        self.guest.unwanted.connect(self.downloads.give_up)
        self.guest.coming = self.downloads.coming
        top.addWidget(self._build_songs(), 1)
        self.panel = QueuePanel()
        self.now_card, self.queue_list, self.skip_btn, self.phone_btn = self.panel.now_card, self.panel.list, self.panel.pass_btn, self.panel.phone_btn
        self.tone_down, self.tone_up, self.rm_btn = self.panel.tone_down, self.panel.tone_up, self.panel.rm_btn
        self.queue_menu = QMenu(self)
        self.up_act = self.queue_menu.addAction(tr("Sposta su"))
        self.down_act = self.queue_menu.addAction(tr("Sposta giù"))
        self.rm_act = self.queue_menu.addAction(tr("Togli dalla coda"))
        self.queue_menu.addSeparator()
        self.pause_act = self.queue_menu.addAction(tr("Pausa dopo questa canzone"))
        self.pause_act.setCheckable(True)
        self.clear_act = self.queue_menu.addAction(tr("Svuota la coda…"))
        top.addWidget(self.panel)

        # barra di riproduzione, sempre visibile
        bar = QFrame()
        bar.setObjectName("bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(24, 14, 24, 14)
        bl.setSpacing(20)
        self.play_btn = QPushButton(tr("Canta"))
        self.play_btn.setObjectName("play")
        self.play_btn.setToolTip(tr("Play / Pausa"))
        self.play_btn.setFixedWidth(134)
        self.play_btn.setIconSize(QSize(26, 26))
        mid = QVBoxLayout()
        mid.setSpacing(0)
        times = QHBoxLayout()
        self.time_label, self.left_label = QLabel("0:00"), QLabel()
        times.addWidget(self.time_label)
        times.addStretch(1)
        times.addWidget(self.left_label)
        self.pos_slider = SongBar()
        mid.addLayout(times)
        mid.addWidget(self.pos_slider)
        self.mixer_btn = QPushButton(tr("Mixer"))
        for b in (self.mixer_btn, self.mics_btn):
            b.setToolTip(tr("Microfoni, musica, eco, tono e ritardo del testo"))
        self.show_btn = QPushButton()
        self.bar_volumes = VolumeControls(self.base_vol, settings.mic_volume, settings.mic_muted)
        self.mic_vol, self.mic_mute = self.bar_volumes.mic, self.bar_volumes.mute
        bl.addWidget(self.play_btn)
        bl.addLayout(mid, 1)
        for w in (self.bar_volumes, self.mixer_btn, self.show_btn):
            bl.addWidget(w)
        lay.addWidget(bar)

        self._fill_devices(enable_audio_devices)
        self._apply_view()
        self.set_theme(self.settings.theme)
        self._apply_background()
        self._apply_karaoke_look()
        self._label_tv(False)
        self._wire()
        self._apply_all()
        self.refresh_library()
        self.refresh_queue()
        self._idle()

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._refresh_position)
        self._timer.start()

    # ------------------------------------------------------------------ costruzione
    @staticmethod
    def _flat(text: str, checkable: bool = False) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("flat")
        b.setCheckable(checkable)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _build_songs(self) -> QWidget:
        w = QWidget()
        w.setObjectName("plain")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(20, 14, 24, 0)
        head.setSpacing(18)
        self.logo = LogoWidget()
        head.addWidget(self.logo)
        self.search = QLineEdit()
        self.search.setObjectName("bigsearch")
        self.search.setPlaceholderText(tr("Titolo, artista, codice o link di YouTube"))
        self.search.setAccessibleName(tr("Cerca"))
        self.search.setClearButtonEnabled(True)
        head.addWidget(self.search, 1)
        v.addLayout(head)
        row = QHBoxLayout()
        row.setContentsMargins(24, 4, 24, 6)
        row.setSpacing(24)
        self.f_all, self.f_fav, self.f_new = (self._flat("", True) for _ in range(3))
        self.filters = QButtonGroup(self)
        for b in (self.f_all, self.f_fav, self.f_new):
            self.filters.addButton(b)
            row.addWidget(b)
        self.f_all.setChecked(True)
        self.coming_btn = self._flat("")  # compare mentre si scarica qualcosa
        self.coming_btn.hide()
        row.addWidget(self.coming_btn)
        row.addStretch(1)
        self.add_menu = QMenu(self)
        self.online_act = self.add_menu.addAction(tr("Cerca su YouTube e sui siti…"))
        self.import_files_btn = self.add_menu.addAction(tr("Importa file…"))
        self.import_dir_btn = self.add_menu.addAction(tr("Importa cartella…"))
        self.open_act = self.add_menu.addAction(tr("Suona un file senza aggiungerlo…"))
        self.add_menu.addSeparator()
        self.covers_btn = self.add_menu.addAction(tr("Cerca copertine mancanti"))
        self.lyrics_btn_all = self.add_menu.addAction(tr("Cerca testi mancanti"))
        self.sync_all_btn = self.add_menu.addAction(tr("Sincronizza i testi di tutti i brani"))
        self.add_menu.addSeparator()
        self.booklet_act = self.add_menu.addAction(tr("Libretto da stampare…"))
        self.add_btn, self.settings_btn = self._flat(tr("Aggiungi brani")), self._flat(tr("Impostazioni"))
        self.mics_btn = self._flat(tr("Microfoni"))  # vista semplice: apre il mixer, che in basso non c'è
        self.add_btn.clicked.connect(lambda: self.add_menu.popup(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft())))
        for b in (self.add_btn, self.mics_btn, self.settings_btn):
            row.addWidget(b)
        v.addLayout(row)

        self.pages = QStackedWidget()
        self.pages.setObjectName("plain")
        songs = QWidget()
        songs.setObjectName("plain")
        sl = QVBoxLayout(songs)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.list_title = QLabel(tr("BRANI IN LIBRERIA"))  # solo nel Televideo
        self.list_title.setObjectName("listTitle")
        sl.addWidget(self.list_title)
        page = QHBoxLayout()
        page.setSpacing(0)
        self.song_list = SongList(self._no_words)
        page.addWidget(self.song_list, 1)
        self.letter_tabs = LetterTabs()  # solo nel Librone
        self.letter_tabs.chosen.connect(self._jump_to)
        page.addWidget(self.letter_tabs)
        sl.addLayout(page, 1)
        self.hint = QLabel(tr(HINT))
        self.who = WhoBar(self.hint)
        self.update_btn = QPushButton()  # compare solo quando c'è una versione nuova già scaricata
        self.update_btn.setObjectName("primary")
        self.update_btn.hide()
        self.who.layout().addWidget(self.update_btn)
        sl.addWidget(self.who)
        self.pages.addWidget(songs)
        self.downloads.setObjectName("page")
        self.downloads.layout().setContentsMargins(24, 10, 24, 14)
        self.pages.addWidget(self.downloads)
        v.addWidget(self.pages, 1)

        self.song_menu = QMenu(self)
        self.fav_btn = self.song_menu.addAction(tr("Preferito sì/no"))
        self.more_act = self.song_menu.addAction(tr("Altre canzoni di questo artista…"))
        self.edit_btn = self.song_menu.addAction(tr("Modifica dati…"))
        self.song_menu.addSeparator()
        self.lyrics_btn = self.song_menu.addAction(tr("Cerca testo…"))
        self.prep_btn = self.song_menu.addAction(tr("Sincronizza testo…"))
        self.timing_btn = self.song_menu.addAction(tr("Editor tempi…"))
        self.no_lyrics_btn = self.song_menu.addAction(tr("Togli testo"))
        self.song_menu.addSeparator()
        self.cover_btn = self.song_menu.addAction(tr("Cambia copertina…"))
        self.song_menu.addSeparator()
        self.del_btn = self.song_menu.addAction(tr("Rimuovi dalla libreria"))
        return w

    def _show_song_menu(self, pos) -> None:
        item = self.song_list.itemAt(pos)
        if item:  # sullo spazio vuoto niente menu
            self.song_list.setCurrentItem(item)
            self.song_menu.popup(self.song_list.viewport().mapToGlobal(pos))

    def _show_queue_menu(self, pos) -> None:
        item = self.queue_list.itemAt(pos)
        if item:
            self.queue_list.setCurrentItem(item)
        for act in (self.up_act, self.down_act, self.rm_act):
            act.setEnabled(item is not None)
        self.queue_menu.popup(self.queue_list.viewport().mapToGlobal(pos))

    def _build_settings(self) -> QTabWidget:
        tabs, s = QTabWidget(), self.settings
        tabs.setDocumentMode(True)
        # aspetto
        look = QWidget()
        lf = QFormLayout(look)
        self.view_box = QComboBox()
        for name in VIEWS:
            self.view_box.addItem(tr(name))
        self.view_box.setCurrentIndex(int(s.simple_view))
        lf.addRow(tr("Finestra principale"), self.view_box)
        self.looks = QListWidget()  # un clic o le frecce: si vede subito
        self.looks.setObjectName("looks")
        self.looks.setAccessibleName(tr("Grafica"))
        self.looks.setViewMode(QListView.IconMode)
        self.looks.setMovement(QListView.Static)
        self.looks.setResizeMode(QListView.Adjust)
        self.looks.setIconSize(QSize(108, 69))
        self.looks.setFixedHeight(228)
        for t in themes.THEMES.values():
            it = QListWidgetItem(miniature(t), tr(t.label))
            it.setData(Qt.UserRole, t.name)
            it.setSizeHint(QSize(134, 104))
            self.looks.addItem(it)
        lf.addRow(tr("Grafica"), self.looks)
        self.lang_box = QComboBox()
        for code, name in i18n.LANGUAGES.items():
            self.lang_box.addItem(name, code)
        self.lang_box.setCurrentIndex(self.lang_box.findData(i18n.language()))
        lf.addRow(tr("Lingua"), self.lang_box)
        self.screen_box = QComboBox()
        lf.addRow(tr("Schermo della TV"), self.screen_box)
        self.case_box = QComboBox()
        for key, label in CASES.items():
            self.case_box.addItem(tr(label), key)
        self.case_box.setCurrentIndex(max(self.case_box.findData(s.lyrics_case), 0))
        lf.addRow(tr("Testo della canzone"), self.case_box)
        self.duet_box = QCheckBox(tr("Duetto: alterna due colori riga per riga (se il testo non ha M:/F:/D:)"))
        self.duet_box.setChecked(s.duet_auto)
        lf.addRow("", self.duet_box)
        self.kbg_img_btn, self.kbg_clear_btn = QPushButton(tr("Scegli immagine…")), QPushButton(tr("Togli"))
        self.kbg_img_label = QLabel()
        self.bg_btn, self.bg_clear_btn, self.bg_label = QPushButton(tr("Scegli immagine…")), QPushButton(tr("Togli")), QLabel()
        for title, pick, clear, label in ((tr("Sfondo della TV"), self.kbg_img_btn, self.kbg_clear_btn, self.kbg_img_label),
                                          (tr("Sfondo del programma"), self.bg_btn, self.bg_clear_btn, self.bg_label)):
            row = QHBoxLayout()
            label.setObjectName("muted")
            label.setMinimumWidth(1)  # un nome lungo si taglia
            row.addWidget(pick)
            row.addWidget(clear)
            row.addWidget(label, 1)
            lf.addRow(title, row)
        self.bg_opacity = _slider(s.background_opacity)
        self.bg_opacity.setToolTip(tr("Trasparenza: a sinistra l'immagine quasi non si vede, a destra si vede tutta"))
        lf.addRow(tr("Visibilità dello sfondo"), self.bg_opacity)
        tabs.addTab(look, tr("Aspetto"))
        # libreria
        act = QWidget()
        av = QVBoxLayout(act)
        av.setContentsMargins(12, 16, 12, 12)
        av.setSpacing(12)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.import_label = QLabel(tr("Nessuna importazione in corso"))
        self.import_bar = QProgressBar()
        self.import_bar.setVisible(False)
        self.import_cancel = QPushButton(tr("Annulla importazione"))
        self.import_cancel.setVisible(False)
        self.folder_label = QLabel(str(self.library.root))
        self.folder_label.setObjectName("muted")
        self.folder_label.setWordWrap(True)
        self.folder_btn = QPushButton(tr("Cambia cartella dei brani…"))
        for x in (self.folder_label, self.folder_btn, self.import_label, self.import_bar, self.import_cancel, self.status):
            av.addWidget(x, 0, Qt.AlignLeft if isinstance(x, QPushButton) else Qt.Alignment())
        av.addStretch(1)
        version = QLabel(f"{NAME} {__version__}")
        version.setObjectName("muted")
        av.addWidget(version)
        tabs.addTab(act, tr("Libreria"))
        self._label_images()
        return tabs

    def _label_images(self) -> None:
        s = self.settings
        for label, clear, path in ((self.bg_label, self.bg_clear_btn, s.background), (self.kbg_img_label, self.kbg_clear_btn, s.lyrics_bg_image)):
            label.setText(Path(path).name if path else tr("Nessuna immagine"))
            clear.setVisible(bool(path))

    # ------------------------------------------------------------------ dispositivi
    def _fill_devices(self, enable: bool) -> None:
        self.music_out.addItem(tr("Predefinito"), "auto")
        for name, desc in self.player.audio_devices():
            if name != "auto":
                self.music_out.addItem(desc, name)
        chosen = self.settings.music_output_device
        if self.music_out.findData(chosen) < 0:  # la TV è spenta: la scelta resta per quando torna
            self.music_out.addItem(tr("Uscita scelta (non collegata)"), chosen)
            self.say(tr("L'uscita della musica scelta non è collegata: uso quella predefinita."))
        self.music_out.setCurrentIndex(self.music_out.findData(chosen))
        if enable:
            try:
                self._ins = devices.mic_inputs(devices.input_devices())
                self._outs = {name: d.index for name, d in devices.by_name(devices.output_devices()).items()}
            except Exception as e:  # PortAudio non disponibile
                self.say(tr("Audio microfono non disponibile: {}", e))
        self._fill_screens()
        s = self.settings
        if s.mics is None:  # prima volta, o impostazioni fino alla 1.2.2
            old = next((k for k, v in self._ins.items() if v == (s.mic_input_device, 0)), "")
            saved = [old]  # nessuno finché non lo si sceglie: aperto da solo potrebbe fischiare nelle casse
            if self._ins and not old and s.mic_mode == "usb":
                self.say(tr("Per cantare al microfono sceglilo nel Mixer."))
        else:
            saved = [m.get("input", "") for m in s.mics]
        out = s.mic_output_device
        if not isinstance(out, str):
            out = next((k for k, v in self._outs.items() if v == out), next(iter(self._outs), ""))
        for combo in self.mic_ins:
            combo.addItem(tr("Nessuno"), "")
        for combo, names, name in (*((c, self._ins, n) for c, n in zip(self.mic_ins, saved + [""] * len(MIC_NAMES))),
                                   (self.mic_out, self._outs, out)):
            for k in names:
                combo.addItem(k, k)
            if name and name not in names:  # scollegato: la scelta resta per quando torna
                combo.addItem(name, name)
            combo.setCurrentIndex(max(combo.findData(name), 0))

    def _fill_screens(self, *_) -> None:
        """Anche quando si accende o si spegne uno schermo."""
        box, chosen = self.screen_box, self.settings.karaoke_screen
        box.blockSignals(True)
        box.clear()
        box.addItem(tr("Automatico (il secondo schermo)"), "")
        for s in QApplication.screens():
            size = s.size() * s.devicePixelRatio()
            box.addItem(f"{s.name()} ({size.width()}x{size.height()})", screen_id(s))
        if box.findData(chosen) < 0:
            box.addItem(tr("Schermo scelto (non collegato)"), chosen)
        box.setCurrentIndex(box.findData(chosen))
        box.blockSignals(False)

    def _screen_changed(self, *_) -> None:
        self.settings.karaoke_screen = self.karaoke.screen_name = self.screen_box.currentData()
        self._save_settings()
        if self.karaoke.isVisible():
            self.karaoke.show_on_best_screen()

    # ------------------------------------------------------------------ collegamenti
    def _wire(self) -> None:
        self.karaoke.screen_name = self.settings.karaoke_screen
        self.screen_box.currentIndexChanged.connect(self._screen_changed)
        QApplication.instance().screenAdded.connect(self._fill_screens)
        QApplication.instance().screenRemoved.connect(self._fill_screens)
        self.folder_btn.clicked.connect(self.choose_folder)
        self.settings_btn.clicked.connect(self.settings_dialog.show)
        for b in (self.mixer_btn, self.mics_btn):
            b.clicked.connect(self.show_mixer)
        self.update_btn.clicked.connect(self.ask_restart)
        self.looks.currentItemChanged.connect(lambda it, _old: it and self.set_theme(it.data(Qt.UserRole)))
        self.view_box.currentIndexChanged.connect(self._view_changed)
        self.lang_box.currentIndexChanged.connect(lambda _i: self.set_language(self.lang_box.currentData()))
        self.phone_btn.clicked.connect(self.show_guest_dialog)
        self.duet_box.toggled.connect(self._karaoke_look_changed)
        self.case_box.currentIndexChanged.connect(self._karaoke_look_changed)
        self.kbg_img_btn.clicked.connect(self.choose_karaoke_image)
        self.kbg_clear_btn.clicked.connect(lambda: self._set_karaoke_image(""))
        self.bg_btn.clicked.connect(self.choose_background)
        self.bg_clear_btn.clicked.connect(self.clear_background)
        self.bg_opacity.valueChanged.connect(self._background_opacity_changed)
        self.bg_opacity.sliderReleased.connect(self._save_settings)
        self.open_act.triggered.connect(self.choose_file)
        self.karaoke.key_toggle.connect(self.play_pause)
        self.play_btn.clicked.connect(self.play_pause)
        self.skip_btn.clicked.connect(self.play_next)
        self.show_btn.setCheckable(True)  # acceso (colore del tema) = finestra aperta
        self.show_btn.clicked.connect(self.karaoke.toggle_visible)
        self.karaoke.visibility_changed.connect(self._label_tv)
        for s in (self.base_vol, self.mic_vol, self.reverb, self.mic_gate, *self.mic_vols):
            s.valueChanged.connect(self._changed)
        for b in (self.mic_mute, self.mic_fb, *self.mic_mutes):
            b.toggled.connect(self._changed)
        self.delay.valueChanged.connect(self._changed)
        self.pitch.valueChanged.connect(self._pitch_changed)
        self.speed.valueChanged.connect(self._tempo_changed)
        self.tone_down.clicked.connect(lambda: self.change_tone(-1))
        self.tone_up.clicked.connect(lambda: self.change_tone(1))
        for c in (self.mode, self.music_out, *self.mic_ins, self.mic_out):
            c.currentIndexChanged.connect(self._changed)
        self.test_btn.clicked.connect(self.test_audio)
        self.pos_slider.sliderReleased.connect(self._seek)
        # libreria
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self._search_enter)
        QShortcut(Qt.Key_Down, self.search, context=Qt.WidgetShortcut).activated.connect(self._to_list)
        self.filters.buttonClicked.connect(lambda _b: self.pages.setCurrentIndex(0))
        self.filters.buttonToggled.connect(lambda _b, on: on and self.refresh_library())
        self.song_list.itemSelectionChanged.connect(self._song_chosen)
        self.song_list.more_of.connect(self.search_online)
        self.more_act.triggered.connect(lambda: (s := self.selected_song()) and self.search_online(s.artist or s.title))
        self.who.named.connect(self.enqueue_for)
        self.who.online.connect(lambda: self.search_online(self.search.text()))
        self.online_act.triggered.connect(lambda: self.search_online(self.search.text()))
        self.coming_btn.clicked.connect(lambda: self.pages.setCurrentWidget(self.downloads))
        self.downloads.back.connect(lambda: self.pages.setCurrentIndex(0))
        self.manager.changed.connect(self._label_filters)
        self.booklet_act.triggered.connect(self.print_booklet)
        self.song_list.itemActivated.connect(lambda _i: self.choose_selected())
        self.song_list.sing.connect(self.choose_selected)
        self.covers_btn.triggered.connect(self.fetch_missing_covers)
        self.lyrics_btn_all.triggered.connect(self.fetch_missing_lyrics)
        self.sync_all_btn.triggered.connect(self.sync_all)
        self.cover_btn.triggered.connect(self.choose_cover)
        self.song_list.setContextMenuPolicy(Qt.CustomContextMenu)  # anche da tastiera (tasto Menu)
        self.song_list.customContextMenuRequested.connect(self._show_song_menu)
        self.import_files_btn.triggered.connect(self.choose_import_files)
        self.import_dir_btn.triggered.connect(self.choose_import_dir)
        self.fav_btn.triggered.connect(self.toggle_favorite)
        self.edit_btn.triggered.connect(self.edit_selected)
        self.lyrics_btn.triggered.connect(self.search_lyrics)
        self.prep_btn.triggered.connect(self.prepare_karaoke)
        self.timing_btn.triggered.connect(self.edit_timing)
        self.no_lyrics_btn.triggered.connect(self.remove_lyrics)
        self.del_btn.triggered.connect(self.remove_selected)
        self.import_cancel.clicked.connect(lambda: self._worker and self._worker.cancel())
        # coda
        self.queue_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.queue_list.customContextMenuRequested.connect(self._show_queue_menu)
        self.up_act.triggered.connect(lambda: self.move_selected(-1))
        self.down_act.triggered.connect(lambda: self.move_selected(1))
        for signal in (self.rm_btn.clicked, self.rm_act.triggered,
                       QShortcut(Qt.Key_Delete, self.queue_list, context=Qt.WidgetShortcut).activated):
            signal.connect(self.dequeue_selected)
        self.clear_act.triggered.connect(self._ask_clear)
        self.pause_act.toggled.connect(self.set_pause_after)
        self.queue_list.model().rowsMoved.connect(self._queue_dragged)

    def set_language(self, code: str) -> None:
        self.settings.language = i18n.set_language(code)
        for w in (self, self.karaoke):
            i18n.retranslate(w)
        for i, t in enumerate(themes.THEMES.values()):
            self.looks.item(i).setText(tr(t.label))
        self.panel.set_theme(themes.get(self.settings.theme))
        self.mixer.refresh()
        self.who.refresh()
        self._label_filters()
        self._label_images()
        self._apply_view()
        if not self.update_btn.isHidden():
            self.update_btn.setText(tr("Aggiorna alla versione {}", self._update_version))
        self.downloads.refresh()
        self._sync_mic()
        self._update_now()
        self._save_settings()

    def _apply_background(self) -> None:
        s = self.settings
        ok = self.root.set_image(s.background, s.background_opacity)
        self._label_images()
        if s.background and not ok:
            self.bg_label.setText(tr("Immagine non trovata: {}", Path(s.background).name))
        self._restyle()

    def _restyle(self) -> None:
        t = themes.get(self.settings.theme)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(themes.stylesheet(t, translucent=self.root.has_image))
        self.root.set_theme(t)

    # ------------------------------------------------------------------ aggiornamento
    def use_updater(self, updater) -> None:
        self.updater = updater
        updater.ready.connect(self._update_ready)
        updater.progress.connect(self._update_progress)
        updater.start()

    def _update_progress(self, version: str, percent: int) -> None:
        self.hint.setText(tr("Scarico la versione {}: {}%", version, percent) if percent >= 0 else self._hint())

    def _update_ready(self, version: str) -> None:
        self._update = self._update_version = version
        self.update_btn.setText(tr("Aggiorna alla versione {}", version))
        self.update_btn.show()
        self.hint.hide()

    def _offer_update(self) -> None:
        """Chiede una volta sola, e mai mentre qualcuno canta o la TV è accesa; poi resta il pulsante."""
        busy = self._pending is not None or self.karaoke.isVisible() or (self.karaoke.kind is not None and self.player.is_playing())
        if not self._update or busy or QApplication.activeModalWidget() is not None:
            return
        self._update = ""
        self.ask_restart()

    def ask_restart(self) -> None:
        box = QMessageBox(QMessageBox.Question, NAME, tr("La nuova versione di Soprano è pronta. Riavvio adesso?"), parent=self)
        yes = box.addButton(tr("Riavvia adesso"), QMessageBox.AcceptRole)
        box.addButton(tr("Più tardi"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.restart_to_update()

    def restart_to_update(self) -> None:
        from karaoke import updates
        try:
            updates.start_install(self.updater.app)
        except OSError as e:
            self.say(tr("Aggiornamento non riuscito: {}", e))
            return
        self.close()

    # ------------------------------------------------------------------ cellulare e serata
    def show_guest_dialog(self) -> None:
        if not self.guest.running:  # il pulsante dice «Mostra il QR in TV»: si accende e basta
            try:
                self.guest.start()
            except OSError as e:
                self.say(tr("Non riesco ad accendere il servizio: {}", e))
                return
        if self.karaoke.kind is None and self._pending is None:
            self._idle()
            self.karaoke.show_on_best_screen()
        GuestDialog(self.guest, self).exec()
        self._show_free()

    def _guest_added(self, text: str) -> None:
        self.say(text)
        self.refresh_queue()

    def _download_ready(self, song_id: int, singer: str) -> None:
        """La canzone che un telefono aveva fatto scaricare è arrivata."""
        song = self.library.get(song_id)
        if song:
            self.library.queue_add(song_id, singer)
            self._guest_added(tr("In coda: {}", song.label))

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Cartella dei brani"), str(self.library.root))
        if folder:
            self.settings.library_dir = folder
            self._save_settings()
            self.folder_label.setText(folder)
            self.say(tr("Cartella nuova dalla prossima apertura di Soprano. I brani di adesso restano in {}", self.library.root))

    def show_mixer(self) -> None:
        self.mixer.show()
        self.mixer.raise_()
        self.mixer.activateWindow()

    def listen_for(self, n: int) -> None:
        """«Parlaci dentro»: si ascoltano gli ingressi liberi finché in uno c'è una voce."""
        if self._listener is not None:
            return
        taken = {m["input"] for m in self.settings.mics}
        inputs = {k: v for k, v in self._ins.items() if k not in taken and not devices.is_virtual(k)}
        if not inputs:
            self.say(tr("Non ci sono altri microfoni collegati."))
            return
        self._listener = listener = devices.Listener(inputs)
        listener.start()
        ear, begun, timer = self.mixer.ears[n], time.monotonic(), QTimer(self)
        ear.setText(tr("Ti ascolto…"))

        def check() -> None:
            name, elapsed = listener.best(), time.monotonic() - begun
            if elapsed < 0.5:  # il rumore del clic
                listener.peaks.clear()
            elif name or elapsed > LISTEN:
                timer.stop()
                timer.deleteLater()
                listener.stop()
                self._listener = None
                ear.setText(tr("Parlaci dentro"))
                if name:
                    self.mic_ins[n].setCurrentIndex(self.mic_ins[n].findData(name))
                self.say(tr("Trovato: {}", name) if name else
                         tr("Non ho sentito nessuno: riprova più vicino al microfono, o sceglilo dall'elenco."))
        timer.timeout.connect(check)
        timer.start(100)

    def _label_tv(self, on: bool) -> None:
        self.show_btn.setChecked(on)
        if self.settings.simple_view:  # quello che fa il tasto, non com'è la TV adesso
            self.show_btn.setText(tr("Togli dalla TV") if on else tr("Mostra in TV"))
        else:
            self.show_btn.setText(tr("TV accesa") if on else tr("TV spenta"))

    @staticmethod
    def _label(song: Song) -> Label:
        return Label(song_code(song.code), song.title, song.artist)

    def _update_now(self) -> None:
        """Chi canta, chi viene dopo, i tempi: pannello, TV e telefoni."""
        queue = self.library.queue_list()
        playing = self.karaoke.kind is not None
        running = playing and self.player.is_playing()
        item = self._now_item or self._pending
        if item:
            caption = tr(themes.get(self.settings.theme).live) if playing else tr("Tocca a")
        elif self.now:  # un file aperto a mano
            caption = tr(themes.get(self.settings.theme).live)
        else:
            item = next(iter(queue), None)
            caption = tr("Il prossimo") if item else tr("Microfono libero")
        busy = bool(playing or self._pending or queue)
        self.song_list.set_busy(busy)
        self.skip_btn.setVisible(busy or not self.settings.simple_view)
        if self.settings.simple_view:
            if self._now_item or self._pending or self.now:
                caption = tr("Canta {}", item.singer) if item and item.singer else tr("Adesso") if playing else tr("Tra poco")
            else:
                caption = tr("La prossima") if item else ""
            self.now_card.set_content(caption, *((item.song.title, item.song.artist) if item else (self.now, "") if self.now else
                                                 (tr("Scegli una canzone"), tr("e premi Canta"))))
        elif item and item.singer:
            self.now_card.set_content(caption, item.singer, item.song.label)
        elif item:
            self.now_card.set_content(caption, item.song.title, item.song.artist)
        else:
            self.now_card.set_content(caption, self.now or tr("Chi canta?"), "" if self.now else tr("Scegli un brano e mettilo in coda"))
        self.now_card.set_active(running)
        self.logo.set_active(running)
        if running != self._running:
            self._running = running
            self.play_btn.setIcon(icon("pause" if running else "play", themes.get(self.settings.theme).on_accent, 26))
        self.play_btn.setText(tr("Pausa") if running else tr("Canta"))
        after, singing = queue[0] if queue else None, item if self._now_item or self._pending else None
        self.mixer.set_singer(singing.singer if singing else "")
        self.karaoke.lyrics_view.set_people(
            singing.singer if singing and playing else "",
            "" if after is None else tr("Poi {}, {}", after.singer, after.song.title) if after.singer else tr("Poi {}", after.song.title))
        self.guest.now = (singing.singer, singing.song.title, singing.song.artist) if singing else ("", self.now, "")

    def _show_free(self) -> None:
        """Nessuno canta: in TV il microfono libero, il QR se i telefoni sono accesi e qualche canzone per cominciare."""
        view = self.karaoke.lyrics_view
        if self.karaoke.kind is None and self._pending is None and not view.message():
            songs = sorted(self.library.search(), key=lambda s: (not s.favorite, -s.added))
            view.set_free(True, self.guest.url() if self.guest.running else "", [self._label(s) for s in songs[:3]])

    def set_pause_after(self, on: bool) -> None:
        """Finita la canzone in corso non si chiama il prossimo: riparte «Canta»."""
        self.pause_after = on
        self.pause_act.setChecked(on)

    def _apply_karaoke_look(self) -> None:
        s = self.settings
        self.karaoke.set_background(s.lyrics_bg_image)
        self.karaoke.set_case(s.lyrics_case)
        self.karaoke.duet_auto = s.duet_auto

    def _karaoke_look_changed(self, *_) -> None:
        s = self.settings
        s.duet_auto = self.duet_box.isChecked()
        s.lyrics_case = self.case_box.currentData()
        self._apply_karaoke_look()
        self._save_settings()

    def choose_karaoke_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Immagine per la finestra karaoke"), "",
                                              tr("Immagini ({})", "*.png *.jpg *.jpeg *.webp *.bmp"))
        if path:
            self._set_karaoke_image(path)

    def _set_karaoke_image(self, path: str) -> None:
        self.settings.lyrics_bg_image = path
        self._label_images()
        self._apply_karaoke_look()
        self._save_settings()

    def choose_background(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli lo sfondo"), "", tr("Immagini ({})", "*.png *.jpg *.jpeg *.webp *.bmp"))
        if path:
            self.settings.background = path
            self._apply_background()
            self._save_settings()

    def clear_background(self) -> None:
        self.settings.background = ""
        self._apply_background()
        self._save_settings()

    def _background_opacity_changed(self, v: int) -> None:
        self.settings.background_opacity = v
        self.root.set_opacity(v)

    def _save_settings(self) -> None:
        if self._config_path is not None:
            self.settings.save(self._config_path)

    def _hint(self) -> str:
        return tr(SIMPLE_HINT if self.settings.simple_view else HINT)

    def _apply_view(self) -> None:
        """Vista completa o semplice. Poi va chiamata set_theme, che ridisegna tutto."""
        simple = self.settings.simple_view
        self.song_list.delegate.simple = self.panel.simple = simple
        self.bar_volumes.set_simple(simple)
        self.mics_btn.setVisible(simple)
        self.mixer_btn.setVisible(not simple)
        for act in (*self.add_menu.actions()[3:], self.more_act, self.timing_btn, self.no_lyrics_btn, self.cover_btn):
            act.setVisible(not simple)
        self.search.setPlaceholderText(tr("Cerca una canzone") if simple else tr("Titolo, artista, codice o link di YouTube"))
        self.hint.setText(self._hint())
        self.song_list.viewport().update()  # i tasti sulle righe sono disegnati: con un'altra lingua vanno rifatti
        self._label_tv(self.karaoke.isVisible())

    def _view_changed(self, index: int) -> None:
        self.settings.simple_view = bool(index)
        self._apply_view()
        self.set_theme(self.settings.theme)

    def set_theme(self, name: str) -> None:
        t = themes.get(name)
        self.settings.theme = t.name
        self._restyle()
        for w in (self.karaoke, self.panel, self.logo, self.mixer, self.song_list):
            w.set_theme(t)
        self.bar_volumes.set_icon_color(t.on_bar)
        self.pos_slider.set_colors(t.on_bar, "#7d7a74", t.side if t.look == "juke" else t.accent)
        self.list_title.setVisible(t.look == "tele" and not self.settings.simple_view)
        self.refresh_library()  # il Librone ha un altro ordine
        self._running = None  # l'icona di Canta cambia colore
        self._update_now()
        self.looks.blockSignals(True)  # altrimenti rifarebbe tutto una seconda volta
        self.looks.setCurrentRow(list(themes.THEMES).index(t.name))
        self.looks.blockSignals(False)
        self._save_settings()

    def _jump_to(self, row: int) -> None:
        self.song_list.setCurrentRow(row)
        self.song_list.scrollToItem(self.song_list.item(row), QListView.PositionAtTop)

    def _search_changed(self, text: str) -> None:
        self.pages.setCurrentIndex(0)
        self.who.set_text(text.strip())
        self.refresh_library()

    def _search_enter(self) -> None:
        text = self.search.text().strip()
        if is_youtube_url(text):
            self.search.clear()
            self.search_online(text)
        elif text and self.song_list.count() == 1:  # un solo risultato, anche dal codice di un'etichetta
            self.song_list.setCurrentRow(0)
            self.choose_selected()
            self.search.clear()
        elif text and not self.song_list.count():
            self.search_online(text)

    def search_online(self, text: str) -> None:
        self.pages.setCurrentWidget(self.downloads)
        self.downloads.find(text)

    def _to_list(self) -> None:
        self.song_list.setFocus()
        self.song_list.setCurrentRow(0)

    def _library_changed(self) -> None:
        self._wordless.clear()
        self.refresh_library()
        self._fetch_new_covers()

    def _changed(self, *_):
        self._apply_all()
        self.settings.save(self._config_path)

    def _apply_all(self) -> None:
        s = self.settings
        s.base_volume, s.mic_volume, s.reverb = self.base_vol.value(), self.mic_vol.value(), self.reverb.value()
        s.mic_muted, s.lyrics_delay_ms = self.mic_mute.isChecked(), self.delay.value()
        s.mic_gate, s.mic_feedback = self.mic_gate.value(), self.mic_fb.isChecked()
        s.mic_mode = self.mode.currentData()
        s.music_output_device = self.music_out.currentData() or "auto"
        s.mics = [{"input": c.currentData(), "volume": v.value(), "muted": m.isChecked()}
                  for c, v, m in zip(self.mic_ins, self.mic_vols, self.mic_mutes)]
        s.mic_output_device = self.mic_out.currentData()
        self.player.set_volume(s.base_volume)
        self.player.set_audio_device(self._music_device())
        self.karaoke.set_delay_ms(s.lyrics_delay_ms)
        enabled = s.mic_mode == "usb"
        self.mixer.set_mics_enabled(enabled)
        self.bar_volumes.set_mic_enabled(enabled)
        if self.mic is not None:
            self.mic.set_volume(s.mic_volume / 100)
            self.mic.set_reverb(s.reverb / 100)
            self.mic.set_muted(s.mic_muted)
            self.mic.set_gate(s.mic_gate / 100)
            self.mic.set_feedback(s.mic_feedback)
        self._sync_mic()

    def _music_device(self) -> str:
        """L'uscita scelta, se in questo momento c'è (una TV si accende e si spegne): altrimenti quella predefinita."""
        name = self.settings.music_output_device
        return name if name in dict(self.player.audio_devices()) else "auto"

    def _engine_mics(self) -> list[Mic]:
        s = self.settings
        return [Mic(*self._ins[m["input"]], m["volume"] / 100, m["muted"]) for m in s.mics
                if m["input"] in self._ins and not devices.same_cable(m["input"], s.mic_output_device)]

    def _stop_mic(self) -> None:
        self._mic_setup = None
        if self.mic is not None:
            self.mic.stop()
            self.mic = None

    def _sync_mic(self) -> None:
        s = self.settings
        chosen = [m["input"] for m in s.mics if m["input"]]
        want = s.mic_mode == "usb" and bool(chosen) and bool(s.mic_output_device)
        setup = (chosen, s.mic_output_device)
        if not want or setup != self._mic_setup:
            self._stop_mic()
        if not want:
            self.mic_status.setText(tr("Microfono spento") if s.mic_mode == "usb" else tr("Modo mixer: solo musica"))
            return
        if self.mic is None and setup == self._mic_setup:  # non si è aperto: si riprova solo cambiando qualcosa
            return
        mics = self._engine_mics()
        if self.mic is not None:
            for i, m in enumerate(mics):
                self.mic.set_mic(i, m.volume, m.muted)
            return
        self._mic_setup = setup
        missing = [k for k in chosen if k not in self._ins]
        if mics:
            try:
                if s.mic_output_device not in self._outs:
                    raise RuntimeError(tr("{}: non trovato", s.mic_output_device))
                eng = MicEngine(mics, self._outs[s.mic_output_device], volume=s.mic_volume / 100,
                                reverb=s.reverb / 100, muted=s.mic_muted,
                                gate=s.mic_gate / 100, feedback=s.mic_feedback)
                eng.start()
            except Exception as e:
                self.say(tr("Microfono non avviato: {}", e))
                return
            self.mic = eng
            missing += [k for k in chosen if k in self._ins and self._ins[k][0] in eng.failed]
            self.mic_status.setText(tr("Microfoni attivi: {}", len(chosen) - len(missing)))
        if missing:
            self.say(tr("Microfoni non collegati: {}. Ricollegali e riavvia Soprano.", ", ".join(missing)))
        if loops := [k for k in chosen if devices.same_cable(k, s.mic_output_device)]:
            self.say(tr("{}: è lo stesso cavo virtuale dell'uscita microfoni, farebbe un fischio fortissimo. Resta spento.", loops[0]))

    # ------------------------------------------------------------------ copertine
    def _cover_path(self, song: Song):
        return self.library.root / song.folder / covers.NAME

    def _fetch_new_covers(self) -> None:
        new = [s for s in self.library.search() if s.id not in self._known_ids]
        self._known_ids |= {s.id for s in new}
        self.covers.fetch([s for s in new if not self._cover_path(s).is_file()])

    def fetch_missing_covers(self) -> None:
        todo = [s for s in self.library.search() if not self._cover_path(s).is_file()]
        self.say(tr("Cerco {} copertine…", len(todo)) if todo else tr("Tutti i brani hanno già la copertina."))
        self.covers.fetch(todo)

    def fetch_missing_lyrics(self) -> None:
        """Solo i brani audio: i video e i CD+G hanno già le parole a schermo."""
        todo = [s for s in self.library.search() if s.kind == "audio" and find_lrc(self.library.media_path(s)) is None]
        self.say(tr("Cerco {} testi…", len(todo)) if todo else tr("Tutti i brani hanno già il testo."))
        self.lyrics_finder.fetch(todo)

    def choose_cover(self) -> None:
        s = self.selected_song()
        if not s:
            return
        dlg = CoverDialog(f"{s.artist} {s.title}".strip(), self)
        if dlg.exec() == QDialog.Accepted and dlg.data is not None:
            self.set_cover(s, dlg.data)

    def set_cover(self, song: Song, data: bytes) -> None:
        """data vuoto = togli."""
        if not data:
            self._cover_path(song).unlink(missing_ok=True)
        elif not covers.save_cover(self.library.root / song.folder, data):
            self.say(tr("Non riesco a usare questa immagine."))
        self.refresh_library()

    # ------------------------------------------------------------------ libreria
    def _no_words(self, song_id: int) -> bool:
        """Solo audio e senza testo: in TV non si vedrebbe niente. Si guarda una volta sola, quando l'etichetta si vede."""
        if song_id not in self._wordless:
            s = self.library.get(song_id)
            self._wordless[song_id] = bool(s and s.kind == "audio" and find_lrc(self.library.media_path(s)) is None)
        return self._wordless[song_id]

    def _lyrics_changed(self, song_id: int) -> None:
        self._wordless.pop(song_id, None)
        self.song_list.viewport().update()

    def _label_filters(self) -> None:
        songs = self.library.search()
        recent = sum(self._is_new(s) for s in songs)
        self.f_all.setText(tr("Tutte {}", len(songs)))
        self.f_fav.setText(tr("Preferite {}", sum(s.favorite for s in songs)))
        self.f_new.setText(tr("Nuove {}", recent))
        self.f_new.setVisible(0 < recent < len(songs) and not self.settings.simple_view)
        if self.f_new.isHidden() and self.f_new.isChecked():
            self.f_all.setChecked(True)
        coming = sum(w.status in (QUEUED, RUNNING) for w in self.library.wish_list())
        self.coming_btn.setText(tr("In arrivo {}", coming))
        self.coming_btn.setVisible(coming > 0)

    @staticmethod
    def _is_new(song: Song) -> bool:
        return time.time() - song.added < NEW_DAYS * 86400

    def refresh_library(self, *_) -> None:
        self._label_filters()
        selected = self.selected_song()
        bar, shown = self.song_list.verticalScrollBar(), (self.search.text(), self.filters.checkedButton(), self.settings.theme)
        stay = bar.value() if shown == self._listed else None
        self._listed = shown
        songs = self.library.search(self.search.text(), favorites_only=self.f_fav.isChecked())
        if self.f_new.isChecked():
            songs = sorted(filter(self._is_new, songs), key=lambda s: -s.added)
        simple = self.settings.simple_view
        book = themes.get(self.settings.theme).look == "book" and not simple
        if book or simple:  # per titolo, come nei libroni dei locali
            songs.sort(key=lambda s: (initial(s.title), norm(s.title)))
        elif not self.f_new.isChecked():  # i codici di fila anche sulla stessa etichetta
            songs.sort(key=lambda s: (artist_key(s.artist), s.code))
        by_code = self.library.by_code(code_number(self.search.text()) or 0)
        if by_code:  # degli altri restano quelli in cui è scritto proprio così (gli U2), non «Nena - 99…» per il codice A9
            typed = self.search.text().strip().lower()
            songs = [s for s in songs if s.id != by_code.id and typed in s.label.lower()] + [by_code]
        self._refreshing_songs = True
        self.song_list.clear()
        for s in songs:
            it = QListWidgetItem(f"{'★ ' if s.favorite else ''}{s.label}   [{KIND_TAG.get(s.kind, s.kind)}]")
            it.setData(Qt.UserRole, s.id)
            it.setData(CODE_ROLE, s.code)
            it.setData(COVER_ROLE, str(self._cover_path(s)))
            self.song_list.addItem(it)
            if selected and s.id == selected.id:
                self.song_list.setCurrentItem(it)
        self.song_list.arrange([s.artist for s in songs])
        self.song_list.set_hint(tr("Nessun brano trovato") if self.library.count() else
                                tr("Qui ci saranno i tuoi brani.\nScrivi un titolo in alto e premi Invio, o trascina qui i file."))
        if stay is not None:  # stesso elenco con qualche novità: resta fermo dov'era
            self.song_list.doItemsLayout()
            bar.setValue(stay)
        self._refreshing_songs = False
        self._song_chosen()
        first: dict[str, int] = {}
        for i, s in enumerate(songs if book else ()):
            first.setdefault(initial(s.title), i)
        self.letter_tabs.set_letters(first)

    def selected_song(self) -> Song | None:
        it = next(iter(self.song_list.selectedItems()), None)
        return self.library.get(it.data(Qt.UserRole)) if it else None

    def _song_chosen(self) -> None:
        if not self._refreshing_songs:
            s = self.selected_song()
            self.who.set_song(s.title if s and not self.settings.simple_view else "")

    def toggle_favorite(self) -> None:
        s = self.selected_song()
        if s:
            self.library.set_favorite(s.id, not s.favorite)
            self.refresh_library()

    def prepare_karaoke(self) -> None:
        s = self.selected_song()
        if not s:
            self.say(tr("Seleziona un brano della libreria."))
            return
        media = self.library.media_path(s)
        needs_ai = not (media.with_suffix(".lrc").exists() or media.with_suffix(".lrc.orig").exists())
        if self._real_ai and needs_ai:
            from karaoke.separation.hardware import ai_status
            ok, why = ai_status()
            if not ok:
                self.say(why)
                QMessageBox.information(self, tr("Sincronizza testo"), why)
                return
        self.processing.prepare(s.id)
        self.say(tr("Lavoro avviato in background: puoi continuare a cantare."))

    def sync_all(self, quiet: bool = False) -> None:
        """Tutti i brani con un testo a tempi di riga, uno dopo l'altro; quelli già a parole non si rifanno. quiet: all'avvio, da solo."""
        def done(todo, err) -> None:
            for sid in todo or ():
                self.processing.prepare(sid)
            if todo or not quiet:
                self.say(err or (tr("Sincronizzo {} brani in background: puoi continuare a cantare.", len(todo)) if todo
                                 else tr("Tutti i testi sono già sincronizzati.")))
        self._sync_task = Task(lambda: [s.id for s in self.library.search() if needs_word_times(self.library.media_path(s))])
        self._sync_task.result.connect(done)
        self._sync_task.start()

    def remove_lyrics(self) -> None:
        """Per i video che hanno già le parole scritte. Del testo resta una copia (.old)."""
        s = self.selected_song()
        lrc = find_lrc(self.library.media_path(s)) if s else None
        if lrc is None:
            self.say(tr("Questo brano non ha un testo da togliere.") if s else tr("Seleziona un brano della libreria."))
            return
        try:
            with lrclib.WRITING:
                lrclib.keep_copy(lrc)
                lrc.unlink()
        except OSError as e:
            self.say(tr("Non riesco a togliere il testo: {}", e))
            return
        if self._now_item is not None and self._now_item.song.id == s.id:
            self.karaoke.clear_lyrics()
        self._lyrics_changed(s.id)
        self.say(tr("{}: testo tolto. Per riaverlo: «Cerca testo…».", s.label))

    def edit_timing(self) -> None:
        s = self.selected_song()
        if not s:
            self.say(tr("Seleziona un brano della libreria."))
            return
        from karaoke.ui.timing_editor import TimingEditor
        media = self.library.media_path(s)
        lrc = find_lrc(media)
        if lrc is None:
            self.say(tr("Questo brano non ha un testo con i tempi: usa «Cerca testo…» o «Sincronizza testo…»."))
            return
        if not media.is_file():
            self.say(tr("File mancante."))
            return
        if self.karaoke.kind is not None and not self.ask(
                tr("Editor dei tempi"), tr("Il brano in corso si ferma. Apro lo stesso l'editor?")):
            return
        self._put_back(self._now_item)
        self._now_item = None
        self._queue_mode = False
        self._set_tempo(0, 100)
        self.karaoke.open_media(media, self._label(s))
        self.karaoke.show_on_best_screen()
        self.player.pause()
        self.timing_dialog = TimingEditor(self.player, media, lrc, parent=self)
        self.timing_dialog.exec()
        self.timing_dialog = None
        self._idle()

    def print_booklet(self) -> None:
        """Il PDF con i codici, da lasciare sul tavolo."""
        path, _ = QFileDialog.getSaveFileName(self, tr("Libretto da stampare…"), str(Path.home() / tr("Libretto Soprano.pdf")), "PDF (*.pdf)")
        if not path:
            return
        from karaoke.ui.booklet import write_booklet
        try:
            write_booklet(path, self.library.search())
        except OSError as e:
            self.say(tr("Non riesco a scrivere il libretto: {}", e))
            return
        self.say(tr("Libretto salvato: {}", path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def search_lyrics(self) -> None:
        s = self.selected_song()
        if not s:
            self.say(tr("Seleziona un brano della libreria."))
            return
        from karaoke.lyrics.media import duration
        from karaoke.ui.lyrics_dialog import LyricsSearchDialog
        dlg = LyricsSearchDialog(s.label, parent=self, seconds=duration(self.library.media_path(s)))
        dlg.run_search()
        if dlg.exec() == QDialog.Accepted and dlg.chosen():
            r = dlg.chosen()
            try:
                dest = lrclib.save_for_song(self.library.media_path(s), r)
            except OSError as e:
                self.say(tr("Non riesco a salvare il testo: {}", e))
                return
            self.say(tr("Testo salvato ({}).", dest.name) if r.has_sync else
                     tr("Salvato solo il testo senza tempi ({}): serve la sincronizzazione per usarlo.", dest.name))
            self._lyrics_changed(s.id)
            if r.has_sync:
                self.processing.prepare(s.id)  # da tempi di riga a tempi di parola

    def edit_selected(self) -> None:
        s = self.selected_song()
        if not s:
            return
        dlg = EditSongDialog(s, self)
        if dlg.exec() == QDialog.Accepted:
            title, artist, genre, lang = dlg.values()
            if not title or not self.library.update_song(s.id, title, artist, genre, lang):
                QMessageBox.warning(self, tr("Modifica"), tr("Titolo vuoto, oppure esiste già un brano uguale."))
                return
            self.refresh_library()
            self.refresh_queue()

    def remove_selected(self) -> None:
        s = self.selected_song()
        if not s:
            return
        if self.ask(tr("Rimuovi"),
                    tr("Tolgo «{}» dalla libreria e cancello la sua copia?\nIl file originale da cui l'hai importato non viene toccato.", s.label)):
            self.library.remove_song(s.id)
            self.refresh_library()
            self.refresh_queue()

    # ------------------------------------------------------------------ importazione
    def choose_import_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Importa brani"), "", tr("Brani e archivi ({})", IMPORT_FILTER))
        if paths:
            self.start_import(paths)

    def choose_import_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Importa cartella"))
        if d:
            self.start_import([d])

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.start_import(paths)
            ev.acceptProposedAction()

    def start_import(self, paths: list[str]) -> bool:
        if self._worker is not None and self._worker.job.is_alive():
            self.say(tr("C'è già un'importazione in corso"))
            return False
        self._worker = ImportWorker(self.library, [str(p) for p in paths])
        self._worker.progress.connect(self._import_progress)
        self._worker.done.connect(self._import_done)
        self.import_bar.setVisible(True)
        self.import_cancel.setVisible(True)
        self.import_bar.setRange(0, 0)
        self.import_label.setText(tr("Importazione…"))
        self._worker.job.start()
        return True

    def _import_progress(self, done: int, total: int, name: str) -> None:
        self.import_bar.setRange(0, max(total, 1))
        self.import_bar.setValue(done)
        self.import_label.setText(tr("Importazione {}/{}: {}", done, total, name))

    def _import_done(self, rep: ImportReport) -> None:
        self.import_bar.setVisible(False)
        self.import_cancel.setVisible(False)
        text = rep.summary()
        extra = rep.errors[:3] + [tr("già presente: {}", d) for d in rep.duplicates[:3]]
        self.import_label.setText(text + ("\n" + "\n".join(extra) if extra else ""))
        self.last_report = rep
        self._arrived(rep)
        self.say(f"{text}. {rep.errors[0]}" if rep.errors else text)
        self.import_finished.emit(rep)
        if self._worker is not None:
            self._worker.job.join()

    def _arrived(self, rep: ImportReport) -> None:
        self._library_changed()
        for sid in rep.attached:  # come quando si salva un testo trovato: i soli tempi di riga diventano parola per parola
            song = self.library.get(sid)
            if song and needs_word_times(self.library.media_path(song)):
                self.processing.prepare(sid)

    # ------------------------------------------------------------------ coda
    def refresh_queue(self) -> None:
        self._refreshing_queue = True  # non bloccare i segnali del modello: la vista non si aggiornerebbe
        selected, bar = self._selected_queue_id(), self.queue_list.verticalScrollBar()
        stay = bar.value()
        self.queue_list.clear()
        for n, q in enumerate(self.library.queue_list(), 1):
            self._remember(q.singer)
            who = q.singer or "—"
            it = QListWidgetItem(f"{n}. {who}: {q.song.label}   (tonalità {q.tone:+d})")
            it.setData(Qt.UserRole, q.id)
            self.queue_list.addItem(it)
            if q.id == selected:
                self.queue_list.setCurrentItem(it)
        self.queue_list.doItemsLayout()
        bar.setValue(stay)
        self._refreshing_queue = False
        self.panel.refresh()

    def _remember(self, singer: str) -> None:
        """I nomi di stasera sotto i brani. Quelli in vista non si spostano: si sta per cliccarli."""
        if singer and singer not in self.singers[:4]:
            self.singers = [singer] + [s for s in self.singers if s != singer]
            self.who.set_names(self.singers)

    def _selected_queue_id(self) -> int | None:
        it = self.queue_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def ask(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def say(self, text: str) -> None:
        self.status.setText(text)
        self.statusBar().showMessage(text, 6000)
        if self.mixer.isVisible():
            self.mic_status.setText(text)

    def enqueue_selected(self, singer: str = "") -> None:
        s = self.selected_song()
        if not s:
            self.say(tr("Scegli prima un brano nella libreria (un clic sul brano)"))
            return
        self.library.queue_add(s.id, singer)
        self.refresh_queue()
        self.song_list.clearSelection()  # fatto: «chi la canta?» se ne va
        self.say(tr("In coda: {}", s.label))

    def choose_selected(self) -> None:
        """Doppio clic, Invio o il tasto sulla riga. Nella vista semplice, se non c'è altro, la canzone parte subito."""
        free = self.settings.simple_view and self.karaoke.kind is None and self._pending is None and not self.library.queue_list()
        self.enqueue_selected()
        if free and self.play_next():
            self._start_pending()

    def enqueue_for(self, singer: str) -> None:
        self.enqueue_selected(singer)
        self.search.setFocus()
        self.search.selectAll()

    def play_pause(self) -> None:
        """Con un brano in corso: pausa/play. Altrimenti parte la coda, o il brano scelto nella libreria."""
        if self._start_pending():  # chiamato e già pronto: parte subito
            return
        if self.karaoke.kind is not None:
            self.player.toggle()
        elif self.library.queue_list():
            self.play_next()
        else:
            s = self.selected_song()
            if s is None:
                self.say(tr("Niente da suonare: scegli un brano e mettilo in coda"))
            else:
                self.library.queue_add(s.id)
                self.refresh_queue()
                self.play_next()

    def dequeue_selected(self) -> None:
        qid = self._selected_queue_id()
        if qid is not None:
            self.library.queue_remove(qid)
            self.refresh_queue()

    def _ask_clear(self) -> None:
        n = len(self.library.queue_list())
        if n and self.ask(tr("Svuota"), tr("Svuoto la coda? Brani in attesa: {}", n)):
            self.clear_queue()

    def clear_queue(self) -> None:
        self.library.queue_clear()
        self.refresh_queue()

    def move_selected(self, delta: int) -> None:
        qid = self._selected_queue_id()
        if qid is None:
            return
        self.library.queue_move(qid, delta)
        self.refresh_queue()
        self.queue_list.scrollToItem(self.queue_list.currentItem())

    def _queue_dragged(self, *_):
        if self._refreshing_queue:
            return
        ids = [self.queue_list.item(r).data(Qt.UserRole) for r in range(self.queue_list.count())]
        self.library.queue_reorder(ids)
        QTimer.singleShot(0, self.refresh_queue)  # rinumera dopo il trascinamento

    # ------------------------------------------------------------------ riproduzione
    def play_next(self) -> bool:
        """Passa il microfono al prossimo della coda: prima lo chiama, poi parte la sua canzone."""
        item = self.library.queue_pop()
        self.refresh_queue()
        if item is None:
            self._idle()
            return False
        self._now_item = None
        self._queue_mode = False
        self.now = ""
        self.player.stop()
        self._pending, self._called, self._voiced = item, time.monotonic(), 0
        self.karaoke.show_interstitial("")
        self.karaoke.show_on_best_screen()
        if self.interstitial_ms <= 0:
            self._start_pending()
        else:
            self._call()
        self._update_now()
        return True

    def _call(self) -> None:
        """«Tocca a»: il conto alla rovescia, che finisce prima se chi è chiamato comincia a cantare o si preme Canta."""
        item, waited = self._pending, time.monotonic() - self._called
        left = math.ceil(self.interstitial_ms / 1000 - waited)
        loud = self.mic is not None and max(self.mic.levels, default=0.0) > VOICE
        self._voiced = self._voiced + 1 if loud and waited > QUIET else 0
        if left <= 0 or self._voiced > 1:
            self._start_pending()
        else:
            self.karaoke.show_call(Call(item.singer, self._label(item.song), left, self.mic is not None))

    def _idle(self, text: str = "") -> None:
        """Nessun brano in corso: in TV `text`, o il microfono libero. Da qui Canta riparte dalla coda."""
        self._now_item = self._pending = None
        self._queue_mode = False
        self.now = ""
        self.player.stop()
        self.karaoke.show_interstitial(text)
        self._show_free()
        self._update_now()

    def _put_back(self, item: QueueItem | None = None) -> None:
        """Si sta per suonare altro: chi era stato chiamato (o `item`) torna primo in coda."""
        item, self._pending = self._pending or item, None
        if item and self.library.get(item.song.id):
            self.library.queue_add(item.song.id, item.singer, item.tone, first=True)
            self.refresh_queue()

    def _song_failed(self) -> None:
        name, item = self.now, self._now_item
        if self.player.failed == "audio":  # passare al prossimo svuoterebbe la coda senza far cantare nessuno
            why = tr("L'uscita della musica non risponde: controllala nel Mixer.")
            self._put_back(item)
            self._idle(why)
        else:
            why = tr("{}: il file è rovinato, non si può suonare.", name)
            self.play_next() if item else self._idle(why)
        self.say(why)

    def _set_tempo(self, pitch: int, speed: int) -> None:
        for w, v in ((self.pitch, pitch), (self.speed, speed)):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self._tempo_changed()

    def _tempo_changed(self, *_):
        self.player.set_pitch(self.pitch.value())
        self.player.set_speed(self.speed.value() / 100)

    def _pitch_changed(self, value: int) -> None:
        """Cambiato a mano mentre si canta: vale anche la prossima volta."""
        self._tempo_changed()
        if self._now_item is not None:
            self.library.remember_tone(self._now_item.song.id, self._now_item.singer, value)

    def change_tone(self, delta: int) -> None:
        qid = self._selected_queue_id()
        item = next((q for q in self.library.queue_list() if q.id == qid), None)
        if item:
            self.library.queue_set_tone(qid, item.tone + delta)
            self.refresh_queue()

    def _start_pending(self) -> bool:
        item, self._pending = self._pending, None
        if item:
            self._start_item(item)
        return item is not None

    def _start_item(self, item: QueueItem) -> None:
        path = self.library.media_path(item.song)
        self._set_tempo(item.tone, 100)  # la tonalità scelta in coda; velocità normale
        if not self.karaoke.open_media(path, self._label(item.song)):
            self.say(tr("File mancante: {}", item.song.label))
            self.play_next()
            return
        self._queue_mode = True
        self._now_item = item
        self.now = f"{item.singer + ': ' if item.singer else ''}{item.song.label}"
        self._update_now()

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli un brano"), "", tr("Brani karaoke ({});;Tutti i file (*)", FILTER))
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        if classify(path) is None or not Path(path).is_file():
            QMessageBox.warning(self, tr("Brano"), tr("Formato non supportato o file mancante."))
            return False
        self._put_back()
        self._queue_mode = False
        self._now_item = None
        self._set_tempo(0, 100)
        self.karaoke.open_media(path)
        self.now = Path(path).name
        self.karaoke.show_on_best_screen()
        return True

    def test_audio(self) -> None:
        try:
            devices.play_test_tone(self._outs.get(self.mic_out.currentData()))
        except Exception as e:
            self.say(tr("Prova audio non riuscita: {}", e))

    def _seek(self) -> None:
        d = self.player.duration()
        if d > 0:
            self.player.seek(d * self.pos_slider.value() / 1000)

    def _refresh_position(self) -> None:
        d, at = self.player.duration(), self.player.position()
        if d > 0 and not self.pos_slider.isSliderDown():
            self.pos_slider.setValue(int(1000 * at / d))
        self.pos_slider.set_parts(self.karaoke.lyrics_view.parts, d)
        self.time_label.setText(_mmss(at if d > 0 else 0))
        self.left_label.setText(tr("mancano {}", _mmss(d - at)) if d > 0 else "")
        self._update_now()
        self._offer_update()
        qr = self.guest.running and self.karaoke.isVisible()  # gli ospiti devono poterlo leggere anche fra una canzone e l'altra
        self._keep_awake(qr or self._pending is not None or (self.karaoke.kind is not None and self.player.is_playing()))
        if self.mic is not None and self.mic.lost:  # un microfono scollegato: si riparte con gli altri
            self._stop_mic()
            self._sync_mic()
        if self.timing_dialog is not None:
            return
        if self.karaoke.kind is not None and self.player.failed:
            self._song_failed()
        elif self._pending is not None:
            self._call()
        elif self.karaoke.kind is not None and self.player.finished():
            if self._queue_mode and not self.pause_after:
                self.play_next()  # il brano è finito: avanti col prossimo
            else:  # un file aperto a mano, o la pausa chiesta
                self.set_pause_after(False)
                self._idle()

    def _keep_awake(self, on: bool) -> None:
        """Mentre si canta nessuno tocca il PC e Windows spegnerebbe lo schermo (mpv lo evita da solo, ma soltanto coi video)."""
        if on != self._awake:
            self._awake = on
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if on else 0x80000000)  # CONTINUOUS + DISPLAY + SYSTEM

    def closeEvent(self, ev) -> None:
        self._timer.stop()
        self._keep_awake(False)
        self._put_back()
        self._stop_mic()
        self.hide()  # suono e finestre spariscono subito, le attese qui sotto non si vedono
        if self._listener is not None:
            self._listener.stop()
        self.karaoke.close()
        self.player.shutdown()
        if self.updater is not None:
            self.updater.stop()
        self.guest.stop()
        self.manager.pause()
        self.processing.stop()
        self.downloads.close_browsers()
        for x in (self.manager, self.processing, self.covers, self.lyrics_finder, self.guest, self._worker or self.guest):
            x.blockSignals(True)  # quello che finisce adesso non ha più a chi dirlo
        if self._worker is not None and self._worker.job.is_alive():
            self._worker.cancel()
            self._worker.job.join(60)  # finisce di copiare il file a cui era arrivata
        self.manager.wait(8)
        self.processing.wait(3)
        self.library.close()
        super().closeEvent(ev)
