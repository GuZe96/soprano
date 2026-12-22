"""Console: cerca nella libreria, coda dei cantanti, riproduzione, microfono, importazione."""
from __future__ import annotations

import ctypes
import sqlite3
import threading

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider, QSpinBox,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget, QFrame, QMenu,
                               QApplication, QListView)

from karaoke.i18n import tr
from karaoke import __version__, i18n
from karaoke.ui import theme as themes

from karaoke.audio import devices
from karaoke.audio.mic_engine import Mic, MicEngine
from karaoke.config import Settings
from karaoke.importer.importer import ImportReport, import_paths
from karaoke.jobs.covers import CoverFetcher, LyricsFetcher
from karaoke.library import covers
from karaoke.library.db import Library, QueueItem, Song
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
from karaoke.ui.delegates import COVER_ROLE, QueueDelegate, SongDelegate, TileDelegate, song_id
from karaoke.ui.downloads_tab import DownloadsTab
from karaoke.ui.guest_dialog import GuestDialog
from karaoke.ui.now_card import NowCard
from karaoke.ui.branding import NAME, LogoWidget
from karaoke.ui.icons import icon
from karaoke.ui.karaoke_window import KaraokeWindow, screen_id
from karaoke.ui.party_window import PartyWindow
from karaoke.ui.volume_controls import VolumeControls
from karaoke.web.guest_server import GuestServer
from karaoke.ui.lyrics_bg import MODES as KARAOKE_BG
from karaoke.ui.lyrics_view import CASES

FILTER = "*.mp4 *.mkv *.webm *.mp3 *.m4a *.flac *.wav"
IMPORT_FILTER = "*.mp4 *.mkv *.webm *.mp3 *.m4a *.flac *.wav *.lrc *.cdg *.zip"
HINT = "Doppio clic: in coda  ·  clic destro: altre azioni  ·  trascina qui i file"
MIC_NAMES = ("Microfono 1", "Microfono 2", "Microfono 3", "Microfono 4")
KIND_TAG = {"cdg": "CDG", "video": "video", "audio": "LRC"}


def _slider(value: int) -> QSlider:
    s = QSlider(Qt.Horizontal)
    s.setRange(0, 100)
    s.setValue(value)
    return s


class _PopupList(QListWidget):
    """Lista usata come menu: QListWidget da sola ignora Esc e il clic fuori."""

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(ev)

    def event(self, ev) -> bool:
        # il clic fuori arriva qui e non a mousePressEvent: QAbstractScrollArea lo scarta
        if ev.type() == QEvent.MouseButtonPress and not self.rect().contains(ev.position().toPoint()):
            self.close()
            return True
        return super().event(ev)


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
                 enable_audio_devices: bool = True, interstitial_ms: int = 3000,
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
        self._start_token = 0
        self._now_item: QueueItem | None = None  # brano della coda in corso (per la copertina sul disco)
        self._pending: tuple[QueueItem, int] | None = None  # brano annunciato dal cartello, non ancora partito
        self._worker: ImportWorker | None = None
        self._refreshing_queue = False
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
        self.lyrics_finder.changed.connect(lambda sid: self.processing.prepare(sid))
        self.lyrics_finder.finished.connect(lambda m: self.say(m))

        self.guest = GuestServer(library)
        self.guest.queue_changed.connect(self._guest_added)
        self.party = PartyWindow()
        self.party_paused = False
        self._pause_shown = False
        self.queue_delegate = QueueDelegate(self)
        root = BackgroundRoot()
        self.root = root
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        top = QHBoxLayout()  # a sinistra le schede, a destra il disco con la coda (sempre visibile)
        top.setSpacing(0)
        lay.addLayout(top, 1)

        self.settings_tabs = self._build_tabs()  # audio, dispositivi, attività (+ crea la scheda dei download)
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle(tr("Impostazioni"))
        self.settings_dialog.resize(560, 520)
        QVBoxLayout(self.settings_dialog).addWidget(self.settings_tabs)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        sing = QWidget()
        sing.setObjectName("page")
        sl = QVBoxLayout(sing)
        sl.setContentsMargins(24, 10, 24, 14)
        sl.addWidget(self._build_library_panel(), 1)
        self.tabs.addTab(sing, tr("Brani"))
        self.downloads.layout().setContentsMargins(24, 10, 24, 14)
        self.downloads.setObjectName("page")
        self.tabs.addTab(self.downloads, tr("Trova online"))
        corner = QWidget()
        corner.setObjectName("corner")
        cl = QHBoxLayout(corner)
        cl.setContentsMargins(0, 0, 24, 0)
        cl.setSpacing(4)
        self.settings_btn = QPushButton(tr("Impostazioni"))
        self.lang_btn = QPushButton()  # mostra la lingua a cui si passa
        self.lang_btn.clicked.connect(lambda: self.set_language("en" if i18n.language() == "it" else "it"))
        self._label_lang_btn()
        self.look_btn = QPushButton(tr("Grafica"))
        self.look_btn.setToolTip(tr("Cambia l'aspetto del programma"))
        cl.addWidget(self.lang_btn)
        cl.addWidget(self.look_btn)
        cl.addWidget(self.settings_btn)
        self.tabs.setCornerWidget(corner, Qt.TopRightCorner)
        self.logo = LogoWidget()
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(22, 6, 12, 6)
        hl.addWidget(self.logo)
        self.tabs.setCornerWidget(holder, Qt.TopLeftCorner)
        top.addWidget(self.tabs, 1)
        top.addWidget(self._build_queue_panel())

        # barra di riproduzione, sempre visibile
        bar = QFrame()
        bar.setObjectName("bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(20, 12, 20, 12)
        bl.setSpacing(14)
        self.play_btn = QPushButton()  # tasto grande, con l'icona disegnata
        self.play_btn.setObjectName("play")
        self.play_btn.setToolTip(tr("Play / Pausa"))
        self.play_btn.setAccessibleName(tr("Play / Pausa"))
        self.play_btn.setFixedSize(76, 56)
        self.skip_btn = QPushButton(tr("Avanti"))
        self.skip_btn.setObjectName("skip")
        self.skip_btn.setToolTip(tr("Salta / Avanti"))
        mid = QVBoxLayout()
        mid.setSpacing(4)
        self.now_label = QLabel(tr("Nessun brano"))
        self.now_label.setObjectName("now")
        self.now_label.setMinimumWidth(1)  # un titolo lungo si taglia, non spinge via i comandi
        self.pos_slider = QSlider(Qt.Horizontal)
        self.pos_slider.setRange(0, 1000)
        self.time_label = QLabel("0:00 / 0:00")
        self.time_label.setObjectName("muted")
        srow = QHBoxLayout()
        srow.addWidget(self.pos_slider, 1)
        srow.addWidget(self.time_label)
        mid.addWidget(self.now_label)
        mid.addLayout(srow)
        self.show_btn = QPushButton(tr("Finestra karaoke"))
        self.open_btn = QPushButton(tr("Apri brano…"))
        self.party_btn = QPushButton(tr("Serata"))
        self.party_btn.setObjectName("party")
        self.party_btn.setToolTip(tr("Schermo intero con chi canta, il prossimo e la coda"))
        bl.addWidget(self.play_btn)
        bl.addWidget(self.skip_btn)
        bl.addLayout(mid, 1)
        self.bar_volumes = VolumeControls(self.base_vol, self.mic_vol, self.mic_mute)
        bl.addWidget(self.bar_volumes)
        self.party.add_volume_controls(VolumeControls(self.base_vol, self.mic_vol, self.mic_mute))
        bl.addWidget(self.party_btn)
        bl.addWidget(self.show_btn)
        bl.addWidget(self.open_btn)
        lay.addWidget(bar)

        self._fill_devices(enable_audio_devices)
        self.set_theme(self.settings.theme)
        self._apply_background()
        self._apply_karaoke_look()
        self._wire()
        self._apply_all()
        self.refresh_library()
        self.refresh_queue()

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._refresh_position)
        self._timer.start()

    # ------------------------------------------------------------------ costruzione
    def _build_library_panel(self) -> QWidget:
        w = QWidget()
        w.setObjectName("plain")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("bigsearch")
        self.search.setPlaceholderText(tr("Titolo, artista o codice"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(48)
        top.addWidget(self.search, 1)
        self.view_btn = QToolButton()
        self._grid = True
        self.view_btn.setText(tr("Elenco"))
        self.view_btn.setToolTip(tr("Passa da etichette a elenco"))
        self.view_btn.setMinimumSize(96, 48)
        top.addWidget(self.view_btn)
        v.addLayout(top)
        self.f_fav = QCheckBox(tr("Preferiti"))
        top.addWidget(self.f_fav)
        self.song_list = QListWidget()
        self.song_list.setObjectName("tiles")
        self.song_delegate = SongDelegate(self)
        self.tile_delegate = TileDelegate(self)
        self.song_list.setItemDelegate(self.tile_delegate)
        self.song_list.setViewMode(QListView.IconMode)
        self.song_list.setResizeMode(QListView.Adjust)
        self.song_list.setMovement(QListView.Static)
        self.song_list.setUniformItemSizes(True)
        self.song_list.setSpacing(0)
        self.song_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.song_list.setMouseTracking(True)
        self.list_title = QLabel(tr("BRANI IN LIBRERIA"))  # solo nel Televideo
        self.list_title.setObjectName("listTitle")
        page = QHBoxLayout()
        page.setSpacing(0)
        page.addWidget(self.song_list, 1)
        self.letter_tabs = LetterTabs()  # solo nel Librone
        self.letter_tabs.chosen.connect(self._jump_to)
        page.addWidget(self.letter_tabs)
        v.addWidget(self.list_title)
        v.addLayout(page, 1)
        b = QHBoxLayout()
        self.import_menu = QMenu(self)
        self.import_files_btn = self.import_menu.addAction(tr("Importa file…"))
        self.import_dir_btn = self.import_menu.addAction(tr("Importa cartella…"))
        self.import_menu.addSeparator()
        self.covers_btn = self.import_menu.addAction(tr("Cerca copertine mancanti"))
        self.lyrics_btn_all = self.import_menu.addAction(tr("Cerca testi mancanti"))
        self.sync_all_btn = self.import_menu.addAction(tr("Sincronizza i testi di tutti i brani"))
        self.song_menu = QMenu(self)
        self.fav_btn = self.song_menu.addAction(tr("Preferito sì/no"))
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
        t = QToolButton()
        t.setText(tr("Importa"))
        t.setMenu(self.import_menu)
        t.setPopupMode(QToolButton.InstantPopup)
        b.addWidget(t)
        self.update_btn = QPushButton()  # compare solo quando c'è una versione nuova già scaricata
        self.update_btn.setObjectName("primary")
        self.update_btn.hide()
        b.addWidget(self.update_btn)
        self.hint = hint = QLabel(tr(HINT))
        hint.setObjectName("muted")
        b.addWidget(hint, 1, Qt.AlignRight)
        v.addLayout(b)
        return w

    def _show_song_menu(self, pos) -> None:
        item = self.song_list.itemAt(pos)
        if item:  # sullo spazio vuoto niente menu
            self.song_list.setCurrentItem(item)
            self.song_menu.popup(self.song_list.viewport().mapToGlobal(pos))

    def _set_library_view(self, grid: bool) -> None:
        self._grid = grid
        self.view_btn.setText(tr("Elenco") if grid else tr("Etichette"))
        grid = grid or self.view_btn.isHidden()
        self.song_list.setItemDelegate(self.tile_delegate if grid else self.song_delegate)
        self.song_list.setViewMode(QListView.IconMode if grid else QListView.ListMode)
        if grid:
            self.song_list.setResizeMode(QListView.Adjust)
            self.song_list.setMovement(QListView.Static)
        self.song_list.setUniformItemSizes(True)
        self.song_list.scheduleDelayedItemsLayout()
        self.song_list.viewport().update()

    def _build_queue_panel(self) -> QWidget:
        w = QWidget()
        w.setObjectName("side")
        w.setAttribute(Qt.WA_StyledBackground, True)
        w.setFixedWidth(380)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 14)
        v.setSpacing(10)
        self.now_card = NowCard()
        v.addWidget(self.now_card)
        cv = QVBoxLayout()
        cv.setContentsMargins(22, 4, 22, 0)
        cv.setSpacing(8)
        v.addLayout(cv, 1)
        head = QHBoxLayout()
        self.queue_head = QLabel()
        self.queue_head.setObjectName("heading")
        head.addWidget(self.queue_head)
        head.addStretch(1)
        self.phone_btn = QPushButton(tr("Dal cellulare"))
        self.phone_btn.setToolTip(tr("Gli ospiti scelgono i brani dal telefono (QR)"))
        head.addWidget(self.phone_btn)
        cv.addLayout(head)
        self.queue_list = QListWidget()
        self.queue_list.setDragDropMode(QListWidget.InternalMove)
        self.queue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.queue_list.setTextElideMode(Qt.ElideRight)
        self.queue_list.setItemDelegate(self.queue_delegate)
        self.queue_list.setMouseTracking(True)
        cv.addWidget(self.queue_list, 1)
        b = QHBoxLayout()
        b.setSpacing(6)
        self.up_btn, self.down_btn = QPushButton(), QPushButton()
        self.rm_btn, self.clear_btn = QPushButton(tr("Togli")), QPushButton(tr("Svuota"))
        self.up_btn.setToolTip(tr("Sposta su"))
        self.down_btn.setToolTip(tr("Sposta giù"))
        for x in (self.up_btn, self.down_btn, self.rm_btn, self.clear_btn):
            b.addWidget(x)
        b.addStretch(1)
        self.queue_tone = QSpinBox()
        self.queue_tone.setPrefix(tr("Tono "))
        self.queue_tone.setAccessibleName(tr("Tonalità del brano selezionato in coda"))
        self.queue_tone.setRange(-12, 12)
        self.queue_tone.setToolTip(tr("Tonalità del brano selezionato in coda (semitoni)"))
        self.queue_tone.setEnabled(False)
        b.addWidget(self.queue_tone)
        cv.addLayout(b)
        return w

    def _build_tabs(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        # audio
        box = QWidget()
        form = QFormLayout(box)
        s = self.settings
        self.base_vol, self.mic_vol, self.reverb = _slider(s.base_volume), _slider(s.mic_volume), _slider(s.reverb)
        self.mic_gate = _slider(s.mic_gate)
        self.mic_fb = QCheckBox(tr("Anti-ritorno (fischi e eco dalle casse)"))
        self.mic_fb.setChecked(s.mic_feedback)
        self.mic_mute = QCheckBox(tr("Muto microfoni"))
        self.mic_mute.setChecked(s.mic_muted)
        self.delay = QSpinBox()
        self.delay.setRange(-2000, 2000)
        self.delay.setSingleStep(50)
        self.delay.setSuffix(" ms")
        self.delay.setValue(s.lyrics_delay_ms)
        form.addRow(tr("Volume base"), self.base_vol)
        form.addRow(tr("Volume microfoni"), self.mic_vol)
        self.audio_form, self.mic_rows, self.mic_vols, self.mic_mutes = form, [], [], []
        for name, m in zip(MIC_NAMES, (s.mics or []) + [{}] * len(MIC_NAMES)):
            row, vol, mute = QWidget(), _slider(m.get("volume", 100)), QCheckBox(tr("Muto"))
            row.setObjectName("plain")
            vol.setAccessibleName(tr(name))
            mute.setChecked(m.get("muted", False))
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(vol, 1)
            h.addWidget(mute)
            form.addRow(tr(name), row)
            self.mic_rows.append(row)
            self.mic_vols.append(vol)
            self.mic_mutes.append(mute)
        form.addRow(tr("Riverbero"), self.reverb)
        form.addRow(tr("Noise gate (0 = spento)"), self.mic_gate)
        form.addRow("", self.mic_fb)
        form.addRow("", self.mic_mute)
        form.addRow(tr("Ritardo testo (+ = più tardi)"), self.delay)
        self.pitch = QSpinBox()
        self.pitch.setRange(-12, 12)
        self.pitch.setSuffix(tr(" semitoni"))
        self.speed = QSpinBox()
        self.speed.setRange(50, 150)
        self.speed.setSingleStep(5)
        self.speed.setSuffix(" %")
        self.speed.setValue(100)
        form.addRow(tr("Tonalità (brano in corso)"), self.pitch)
        form.addRow(tr("Velocità (brano in corso)"), self.speed)
        tabs.addTab(box, tr("Audio"))
        # aspetto: grafica e sfondo con trasparenza
        look = QWidget()
        lf = QFormLayout(look)
        self.theme_box = QComboBox()
        for name, t in themes.THEMES.items():
            self.theme_box.addItem(tr(t.label), name)
        self.theme_box.setCurrentIndex(self.theme_box.findData(themes.get(s.theme).name))
        lf.addRow(tr("Grafica"), self.theme_box)
        self.bg_btn = QPushButton(tr("Scegli immagine…"))
        self.bg_clear_btn = QPushButton(tr("Togli sfondo"))
        self.bg_opacity = _slider(s.background_opacity)
        self.bg_opacity.setToolTip(tr("Trasparenza: a sinistra l'immagine quasi non si vede, a destra si vede tutta"))
        self.bg_label = QLabel(Path(s.background).name if s.background else tr("Nessuno sfondo"))
        self.bg_label.setObjectName("muted")
        brow = QHBoxLayout()
        brow.addWidget(self.bg_btn)
        brow.addWidget(self.bg_clear_btn)
        lf.addRow(tr("Sfondo del programma"), brow)
        lf.addRow("", self.bg_label)
        lf.addRow(tr("Visibilità dello sfondo"), self.bg_opacity)
        # finestra karaoke: maiuscole, sfondo animato e duetti
        self.case_box = QComboBox()
        for key, label in CASES.items():
            self.case_box.addItem(tr(label), key)
        self.case_box.setCurrentIndex(max(self.case_box.findData(s.lyrics_case), 0))
        lf.addRow(tr("Testo della canzone"), self.case_box)
        self.kbg_box = QComboBox()
        for key, label in KARAOKE_BG.items():
            self.kbg_box.addItem(tr(label), key)
        self.kbg_box.setCurrentIndex(max(self.kbg_box.findData(s.lyrics_bg), 0))
        self.kbg_img_btn = QPushButton(tr("Scegli immagine…"))
        self.kbg_img_label = QLabel(Path(s.lyrics_bg_image).name if s.lyrics_bg_image else "")
        self.kbg_img_label.setObjectName("muted")
        self.duet_box = QCheckBox(tr("Duetto: alterna due colori riga per riga (se il testo non ha M:/F:/D:)"))
        self.duet_box.setChecked(s.duet_auto)
        krow = QHBoxLayout()
        krow.addWidget(self.kbg_box, 1)
        krow.addWidget(self.kbg_img_btn)
        lf.addRow(tr("Sfondo finestra karaoke"), krow)
        lf.addRow("", self.kbg_img_label)
        lf.addRow("", self.duet_box)
        tabs.addTab(look, tr("Aspetto"))
        # dispositivi
        dbox = QWidget()
        dform = QFormLayout(dbox)
        self.mode = QComboBox()
        self.mode.addItem(tr("Microfono USB nel PC"), "usb")
        self.mode.addItem(tr("Mixer (al PC va solo la musica)"), "mixer")
        self.mode.setCurrentIndex(0 if s.mic_mode == "usb" else 1)
        self.music_out, self.mic_out = QComboBox(), QComboBox()
        self.mic_ins = [QComboBox() for _ in MIC_NAMES]
        self.screen_box = QComboBox()
        self.test_btn = QPushButton(tr("Prova audio"))
        dform.addRow(tr("Modo"), self.mode)
        dform.addRow(tr("Uscita musica"), self.music_out)
        for name, combo in zip(MIC_NAMES, self.mic_ins):
            dform.addRow(tr(name), combo)
        dform.addRow(tr("Uscita microfoni"), self.mic_out)
        dform.addRow("", self.test_btn)
        dform.addRow(tr("Schermo del karaoke"), self.screen_box)
        tabs.addTab(dbox, tr("Dispositivi"))
        # attività
        act = QWidget()
        av = QVBoxLayout(act)
        self.status = QLabel("")
        self.import_label = QLabel(tr("Nessuna importazione in corso"))
        self.import_bar = QProgressBar()
        self.import_bar.setVisible(False)
        self.import_cancel = QPushButton(tr("Annulla importazione"))
        self.import_cancel.setVisible(False)
        for x in (self.status, self.import_label, self.import_bar, self.import_cancel):
            av.addWidget(x)
        av.addStretch(1)
        self.folder_label = QLabel(str(self.library.root))
        self.folder_label.setObjectName("muted")
        self.folder_label.setWordWrap(True)
        self.folder_btn = QPushButton(tr("Cambia cartella dei brani…"))
        av.addWidget(self.folder_label)
        av.addWidget(self.folder_btn, 0, Qt.AlignLeft)
        version = QLabel(f"{NAME} {__version__}")
        version.setObjectName("muted")
        av.addWidget(version)
        tabs.addTab(act, tr("Attività"))
        self.downloads = DownloadsTab(self.library, self.downloader, self.manager, self.settings, self._config_path)
        self.downloads.log.connect(self.say)
        self.downloads.library_changed.connect(self._library_changed)
        self.downloads.lyrics_saved.connect(self.processing.prepare)
        self.downloads.files_imported.connect(self._arrived)
        return tabs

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
                self.say(tr("Per cantare al microfono sceglilo in Impostazioni, «Dispositivi»."))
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
        self.look_btn.clicked.connect(self.show_looks)
        self.update_btn.clicked.connect(self.ask_restart)
        self.tabs.tabBar().setDrawBase(False)
        self.theme_box.currentIndexChanged.connect(lambda _i: self.set_theme(self.theme_box.currentData()))
        self.phone_btn.clicked.connect(self.show_guest_dialog)
        self.view_btn.clicked.connect(lambda: self._set_library_view(not self._grid))
        self.party_btn.clicked.connect(self.open_party)
        self.party.play_clicked.connect(self.play_pause)
        self.party.karaoke_clicked.connect(self._party_karaoke)
        self.karaoke.visibility_changed.connect(self.party.karaoke_btn.setChecked)
        self.party.skip_clicked.connect(self.play_next)
        self.party.pause_toggled.connect(self.set_party_pause)
        self.party.phone_clicked.connect(self.show_guest_dialog)
        self.kbg_box.currentIndexChanged.connect(self._karaoke_look_changed)
        self.duet_box.toggled.connect(self._karaoke_look_changed)
        self.case_box.currentIndexChanged.connect(self._karaoke_look_changed)
        self.kbg_img_btn.clicked.connect(self.choose_karaoke_image)
        self.bg_btn.clicked.connect(self.choose_background)
        self.bg_clear_btn.clicked.connect(self.clear_background)
        self.bg_opacity.valueChanged.connect(self._background_opacity_changed)
        self.bg_opacity.sliderReleased.connect(self._save_settings)
        self.open_btn.clicked.connect(self.choose_file)
        self.play_btn.clicked.connect(self.play_pause)
        self.skip_btn.clicked.connect(self.play_next)
        self.show_btn.setCheckable(True)  # acceso (colore del tema) = finestra aperta
        self.show_btn.clicked.connect(self.karaoke.toggle_visible)
        self.karaoke.visibility_changed.connect(self.show_btn.setChecked)
        for s in (self.base_vol, self.mic_vol, self.reverb, self.mic_gate, *self.mic_vols):
            s.valueChanged.connect(self._changed)
        for b in (self.mic_mute, self.mic_fb, *self.mic_mutes):
            b.toggled.connect(self._changed)
        self.delay.valueChanged.connect(self._changed)
        self.pitch.valueChanged.connect(self._tempo_changed)
        self.speed.valueChanged.connect(self._tempo_changed)
        self.queue_tone.valueChanged.connect(self._queue_tone_changed)
        self.queue_list.itemSelectionChanged.connect(self._queue_selection_changed)
        for c in (self.mode, self.music_out, *self.mic_ins, self.mic_out):
            c.currentIndexChanged.connect(self._changed)
        self.test_btn.clicked.connect(self.test_audio)
        self.pos_slider.sliderReleased.connect(self._seek)
        # libreria
        self.search.textChanged.connect(self.refresh_library)
        self.search.returnPressed.connect(self._search_enter)
        QShortcut(Qt.Key_Down, self.search, context=Qt.WidgetShortcut).activated.connect(self._to_list)
        self.f_fav.toggled.connect(self.refresh_library)
        self.song_list.itemActivated.connect(lambda _i: self.enqueue_selected())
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
        self.up_btn.clicked.connect(lambda: self.move_selected(-1))
        self.down_btn.clicked.connect(lambda: self.move_selected(1))
        self.rm_btn.clicked.connect(self.dequeue_selected)
        self.clear_btn.clicked.connect(self._ask_clear)
        self.queue_list.model().rowsMoved.connect(self._queue_dragged)

    def _label_lang_btn(self) -> None:
        other = "en" if i18n.language() == "it" else "it"
        self.lang_btn.setText(other.upper())
        self.lang_btn.setToolTip(i18n.LANGUAGES[other])
        self.lang_btn.setAccessibleName(i18n.LANGUAGES[other])

    def set_language(self, code: str) -> None:
        self.settings.language = i18n.set_language(code)
        for w in (self, self.karaoke, self.party):
            i18n.retranslate(w)
        self._label_lang_btn()
        self._label_queue()
        if not self.update_btn.isHidden():
            self.update_btn.setText(tr("Aggiorna alla versione {}", self._update_version))
        self.downloads.refresh()
        self._sync_mic()
        self._update_party()
        self._save_settings()

    def _apply_background(self) -> None:
        s = self.settings
        ok = self.root.set_image(s.background, s.background_opacity)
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
        self.hint.setText(tr("Scarico la versione {}: {}%", version, percent) if percent >= 0 else tr(HINT))

    def _update_ready(self, version: str) -> None:
        self._update = self._update_version = version
        self.update_btn.setText(tr("Aggiorna alla versione {}", version))
        self.update_btn.show()
        self.hint.hide()

    def _offer_update(self) -> None:
        """Chiede una volta sola, e mai mentre qualcuno canta; poi resta il pulsante."""
        busy = self._pending is not None or (self.karaoke.kind is not None and self.player.is_playing())
        if not self._update or busy or QApplication.activeModalWidget() is not None or self.party.isVisible():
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
        dlg = GuestDialog(self.guest, self)
        dlg.exec()
        self._update_party()

    def _guest_added(self, text: str) -> None:
        self.say(text)
        self.refresh_queue()

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Cartella dei brani"), str(self.library.root))
        if folder:
            self.settings.library_dir = folder
            self._save_settings()
            self.folder_label.setText(folder)
            self.say(tr("Cartella nuova dalla prossima apertura di Soprano. I brani di adesso restano in {}", self.library.root))

    def open_party(self) -> None:
        self.party.set_theme(themes.get(self.settings.theme))
        self.party.karaoke_btn.setChecked(self.karaoke.isVisible())
        self._update_party()
        screens, singing = QApplication.screens(), self.karaoke.best_screen()
        self.party.show()
        if screens:  # non sopra il testo, se c'è un altro schermo
            self.party.windowHandle().setScreen(next((s for s in screens if s is not singing), screens[0]))
        self.party.showFullScreen()
        self.party.raise_()

    def _party_karaoke(self) -> None:
        self.karaoke.toggle_visible()
        if self.karaoke.isVisible():
            self.karaoke.raise_()

    def _set_icons(self) -> None:
        self._play_icon_state = None
        t = themes.get(self.settings.theme)
        self.skip_btn.setIcon(icon("next", t.on_key))
        self.bar_volumes.set_icon_color(t.on_bar)
        self.party.volumes.set_icon_color(t.on_cab)
        self.up_btn.setIcon(icon("up", t.on_side_key))
        self.down_btn.setIcon(icon("down", t.on_side_key))
        self._sync_play_icon()

    def _sync_play_icon(self) -> None:
        playing = bool(self.karaoke.kind is not None and self.player.is_playing())
        if playing != getattr(self, "_play_icon_state", None):
            self._play_icon_state = playing
            self.play_btn.setIcon(icon("pause" if playing else "play", themes.get(self.settings.theme).on_accent, 30))
            self.play_btn.setIconSize(QSize(30, 30))

    def _update_now_card(self) -> None:
        now = self.now_label.text() if self.now_label.text() != tr("Nessun brano") else ""
        who, _, title = now.partition(": ")
        if self._now_item is not None:
            who, title = self._now_item.singer, self._now_item.song.label
        elif not title:
            who, title = ("", now)
        try:
            queue = self.library.queue_list()
        except sqlite3.ProgrammingError:  # libreria già chiusa (chiusura dell'app)
            return
        playing = self.karaoke.kind is not None
        item = self._now_item or (None if now else next(iter(queue), None))
        cover = str(self._cover_path(item.song)) if item else ""
        if now:
            live = themes.get(self.settings.theme).live
            self.now_card.set_content(tr(live) if playing else tr("Tocca a"), who or title, title if who else "", cover)
        elif item:
            self.now_card.set_content(tr("Il prossimo"), item.singer or item.song.label,
                                      item.song.label if item.singer else "", cover)
        else:
            self.now_card.set_content(tr("In attesa"), tr("Nessun brano"), tr("Scegli un brano e mettilo in coda"))
        self.now_card.set_active(bool(playing and self.player.is_playing()))
        after = ""
        if queue:
            q = queue[0]
            after = tr("Poi tocca a {} con {}", q.singer, q.song.label) if q.singer else tr("Poi: {}", q.song.label)
        self.karaoke.lyrics_view.set_people(who if playing else "", after)

    def _update_party(self) -> None:
        self._update_now_card()
        self._sync_play_icon()
        self.logo.set_active(bool(self.karaoke.kind is not None and self.player.is_playing()))
        self.guest.now_text = self.now_label.text() if self.now_label.text() != tr("Nessun brano") else ""
        self.party.set_phone_url(self.guest.url() if self.guest.running else "")
        if self.party.isVisible():
            q = [(it.singer, it.song.label) for it in self.library.queue_list()]
            self.party.update_view(self.guest.now_text, q)

    def set_party_pause(self, on: bool) -> None:
        """«Pausa serata»: ferma il brano e non parte il successivo finché non si riprende."""
        self.party_paused = on
        self._pause_shown = False
        if self.party.pause_btn.isChecked() != on:
            self.party.pause_btn.setChecked(on)
        if on:
            if self.karaoke.kind is not None and self.player.is_playing():
                self.player.pause()
        elif self._start_pending():
            return
        elif self.karaoke.kind is not None and not self.player.finished() and not self.player.is_playing():
            self.player.play()

    def _apply_karaoke_look(self) -> None:
        s = self.settings
        self.karaoke.set_background(s.lyrics_bg, s.lyrics_bg_image)
        self.karaoke.set_case(s.lyrics_case)
        self.karaoke.duet_auto = s.duet_auto
        self.kbg_img_btn.setEnabled(s.lyrics_bg == "immagine")

    def _karaoke_look_changed(self, *_) -> None:
        s = self.settings
        s.lyrics_bg = self.kbg_box.currentData()
        s.duet_auto = self.duet_box.isChecked()
        s.lyrics_case = self.case_box.currentData()
        self._apply_karaoke_look()
        self._save_settings()

    def choose_karaoke_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Immagine per la finestra karaoke"), "",
                                              tr("Immagini ({})", "*.png *.jpg *.jpeg *.webp *.bmp"))
        if path:
            self.settings.lyrics_bg_image = path
            self.kbg_img_label.setText(Path(path).name)
            self._apply_karaoke_look()
            self._save_settings()

    def choose_background(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli lo sfondo"), "", tr("Immagini ({})", "*.png *.jpg *.jpeg *.webp *.bmp"))
        if path:
            self.settings.background = path
            self.bg_label.setText(Path(path).name)
            self._apply_background()
            self._save_settings()

    def clear_background(self) -> None:
        self.settings.background = ""
        self.bg_label.setText(tr("Nessuno sfondo"))
        self._apply_background()
        self._save_settings()

    def _background_opacity_changed(self, v: int) -> None:
        self.settings.background_opacity = v
        self.root.set_opacity(v)

    def _save_settings(self) -> None:
        if self._config_path is not None:
            self.settings.save(self._config_path)

    def set_theme(self, name: str) -> None:
        t = themes.get(name)
        self.settings.theme = t.name
        self._restyle()
        self.karaoke.set_theme(t)
        self.party.set_theme(t)
        self.song_delegate.theme = self.queue_delegate.theme = self.tile_delegate.theme = t
        self.now_card.set_theme(t)
        self.logo.set_theme(t)
        self._set_icons()
        self._label_queue()
        self.list_title.setVisible(t.look == "tele")
        self.view_btn.setVisible(t.look not in ("tele", "book"))  # la loro pagina è già un elenco
        self._set_library_view(self._grid)
        self.queue_list.scheduleDelayedItemsLayout()
        self.refresh_library()  # il Librone ha un altro ordine
        self._update_now_card()
        self.theme_box.blockSignals(True)  # altrimenti rifarebbe tutto una seconda volta
        self.theme_box.setCurrentIndex(self.theme_box.findData(t.name))
        self.theme_box.blockSignals(False)
        self._save_settings()

    def _label_queue(self) -> None:
        t = themes.get(self.settings.theme)
        self.queue_head.setText(tr(t.after).upper() if t.look == "tele" else tr(t.after))

    def show_looks(self) -> None:
        """Le grafiche in miniatura. Un clic (o le frecce) prova e il menu resta aperto; doppio clic, Invio, Esc o un clic fuori chiudono."""
        self.looks = menu = _PopupList(self)
        menu.setWindowFlags(Qt.Popup)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.setAccessibleName(tr("Grafica"))
        menu.setIconSize(QSize(72, 46))
        for t in themes.THEMES.values():
            it = QListWidgetItem(miniature(t), tr(t.label))
            it.setData(Qt.UserRole, t.name)
            it.setSizeHint(QSize(0, 64))
            menu.addItem(it)
            if t.name == self.settings.theme:
                menu.setCurrentItem(it)
        menu.currentItemChanged.connect(lambda it, _old: self.set_theme(it.data(Qt.UserRole)))
        menu.itemActivated.connect(lambda _: menu.close())  # doppio clic o Invio
        menu.resize(290, 64 * menu.count() + 4)
        corner = self.look_btn.mapToGlobal(self.look_btn.rect().bottomRight())
        menu.move(corner.x() - menu.width(), corner.y() + 4)
        menu.show()
        menu.setFocus()

    def _jump_to(self, row: int) -> None:
        self.song_list.setCurrentRow(row)
        self.song_list.scrollToItem(self.song_list.item(row), QListView.PositionAtTop)

    def _search_enter(self) -> None:
        text = self.search.text().strip()
        if is_youtube_url(text):  # un link incollato va nella lista «Da scaricare»
            self.search.clear()
            self.tabs.setCurrentWidget(self.downloads)
            self.downloads.add_link(text)
            return
        if text and self.song_list.count() == 1:  # un solo risultato, anche dal codice di un'etichetta
            self.song_list.setCurrentRow(0)
            self.enqueue_selected()
            self.search.clear()

    def _to_list(self) -> None:
        self.song_list.setFocus()
        self.song_list.setCurrentRow(0)

    def _library_changed(self) -> None:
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
        for row, m in zip(self.mic_rows, s.mics):
            self.audio_form.setRowVisible(row, bool(m["input"]))
        self.player.set_volume(s.base_volume)
        self.player.set_audio_device(self._music_device())
        self.karaoke.set_delay_ms(s.lyrics_delay_ms)
        enabled = s.mic_mode == "usb"
        for w in (self.mic_vol, self.reverb, self.mic_gate, self.mic_fb, self.mic_mute, *self.mic_rows, *self.mic_ins,
                  self.mic_out):
            w.setEnabled(enabled)
        for c in (self.bar_volumes, self.party.volumes):
            c.set_mic_enabled(enabled)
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
            self.status.setText(tr("Microfono spento") if s.mic_mode == "usb" else tr("Modo mixer: solo musica"))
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
            self.status.setText(tr("Microfoni attivi: {}", len(chosen) - len(missing)))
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
    def refresh_library(self, *_) -> None:
        selected = self.selected_song()
        bar, shown = self.song_list.verticalScrollBar(), (self.search.text(), self.f_fav.isChecked(), self.settings.theme)
        stay = bar.value() if shown == self._listed else None
        self._listed = shown
        songs = self.library.search(self.search.text(), "", "", "", self.f_fav.isChecked())
        book = themes.get(self.settings.theme).look == "book"
        if book:  # per titolo, come nei libroni dei locali
            songs.sort(key=lambda s: (initial(s.title), norm(s.title)))
        by_code = self.library.get(song_id(self.search.text()) or 0)
        if by_code:  # degli altri restano quelli in cui è scritto proprio così (gli U2), non «Nena - 99…» per il codice A9
            typed = self.search.text().strip().lower()
            songs = [s for s in songs if s.id != by_code.id and typed in s.label.lower()] + [by_code]
        self.song_list.clear()
        for s in songs:
            it = QListWidgetItem(f"{'★ ' if s.favorite else ''}{s.label}   [{KIND_TAG.get(s.kind, s.kind)}]")
            it.setData(Qt.UserRole, s.id)
            it.setData(COVER_ROLE, str(self._cover_path(s)))
            self.song_list.addItem(it)
            if selected and s.id == selected.id:
                self.song_list.setCurrentItem(it)
        if stay is not None:  # stesso elenco con qualche novità: resta fermo dov'era
            self.song_list.doItemsLayout()
            bar.setValue(stay)
        first: dict[str, int] = {}
        for i, s in enumerate(songs if book else ()):
            first.setdefault(initial(s.title), i)
        self.letter_tabs.set_letters(first)

    def selected_song(self) -> Song | None:
        it = self.song_list.currentItem()
        return self.library.get(it.data(Qt.UserRole)) if it else None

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

    def sync_all(self) -> None:
        """Tutti i brani con un testo a tempi di riga, uno dopo l'altro; quelli già a parole non si rifanno."""
        todo = [s.id for s in self.library.search() if needs_word_times(self.library.media_path(s))]
        for sid in todo:
            self.processing.prepare(sid)
        self.say(tr("Sincronizzo {} brani in background: puoi continuare a cantare.", len(todo)) if todo
                 else tr("Tutti i testi sono già sincronizzati."))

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
        self._start_token += 1
        self._queue_mode = False
        self._set_tempo(0, 100)
        self.karaoke.open_media(media)
        self.karaoke.show_on_best_screen()
        self.player.pause()
        self.timing_dialog = TimingEditor(self.player, media, lrc, parent=self)
        self.timing_dialog.exec()
        self.timing_dialog = None
        self._idle(tr("Scegli un brano dalla console"))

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
            who = q.singer or "—"
            it = QListWidgetItem(f"{n}. {who}: {q.song.label}   (tonalità {q.tone:+d})")
            it.setData(Qt.UserRole, q.id)
            self.queue_list.addItem(it)
            if q.id == selected:
                self.queue_list.setCurrentItem(it)
        self.queue_list.doItemsLayout()
        bar.setValue(stay)
        self._refreshing_queue = False
        self._queue_selection_changed()

    def _selected_queue_id(self) -> int | None:
        it = self.queue_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def ask(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    def say(self, text: str) -> None:
        self.status.setText(text)
        self.statusBar().showMessage(text, 6000)

    def enqueue_selected(self) -> None:
        s = self.selected_song()
        if not s:
            self.say(tr("Scegli prima un brano nella libreria (un clic sul brano)"))
            return
        self.library.queue_add(s.id)
        self.refresh_queue()
        self.say(tr("In coda: {}", s.label))

    def play_pause(self) -> None:
        """Con un brano in corso: pausa/play. Altrimenti parte la coda, o il brano scelto nella libreria."""
        if self._start_pending():  # sul cartello: parte subito il brano annunciato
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
        """Passa al prossimo brano della coda (con il cartello del cantante)."""
        item = self.library.queue_pop()
        self.refresh_queue()
        if item is None:
            self._idle(tr("La coda è finita.\nAggiungi altri brani!"))
            return False
        self._start_token += 1
        self._now_item = None
        self._queue_mode = False
        self.player.stop()
        who = f"{item.singer}\n" if item.singer else ""
        self.karaoke.show_interstitial(f"{who}{item.song.label}")
        self.karaoke.show_on_best_screen()
        token = self._start_token
        self._pending = (item, token)
        if self.interstitial_ms <= 0:
            self._card_done(token)
        else:
            QTimer.singleShot(self.interstitial_ms, lambda: self._card_done(token))
        return True

    def _idle(self, text: str) -> None:
        """Nessun brano in corso (`text` va sulla finestra karaoke): da qui Play riparte dalla coda."""
        self._start_token += 1
        self._now_item = None
        self._queue_mode = False
        self.player.stop()
        self.karaoke.show_interstitial(text)
        self.now_label.setText(tr("Nessun brano"))

    def _put_back(self, item: QueueItem | None = None) -> None:
        """Si sta per suonare altro: chi era annunciato dal cartello (o `item`) torna primo in coda."""
        pending, self._pending = self._pending, None
        if pending and pending[1] == self._start_token:
            item = pending[0]
        if item and self.library.get(item.song.id):
            self.library.queue_add(item.song.id, item.singer, item.tone, first=True)
            self.refresh_queue()

    def _song_failed(self) -> None:
        name, item = self.now_label.text(), self._now_item
        if self.player.failed == "audio":  # passare al prossimo svuoterebbe la coda senza far cantare nessuno
            why = tr("L'uscita della musica non risponde: controllala in Impostazioni, «Dispositivi».")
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

    def _queue_selection_changed(self) -> None:
        qid = self._selected_queue_id()
        item = next((q for q in self.library.queue_list() if q.id == qid), None)
        self.queue_tone.blockSignals(True)
        self.queue_tone.setEnabled(item is not None)
        self.queue_tone.setValue(item.tone if item else 0)
        self.queue_tone.blockSignals(False)

    def _queue_tone_changed(self, value: int) -> None:
        qid = self._selected_queue_id()
        if qid is None or self._refreshing_queue:
            return
        self.library.queue_set_tone(qid, value)
        self.refresh_queue()

    def _card_done(self, token: int) -> None:
        if token == self._start_token and not self.party_paused:  # in pausa serata il brano aspetta
            self._start_pending()

    def _start_pending(self) -> bool:
        pending, self._pending = self._pending, None
        if pending is None or pending[1] != self._start_token:
            return False  # niente in attesa, o nel frattempo è stato premuto «salta»
        self._start_item(pending[0])
        return True

    def _start_item(self, item: QueueItem) -> None:
        path = self.library.media_path(item.song)
        self._set_tempo(item.tone, 100)  # la tonalità scelta in coda; velocità normale
        if not self.karaoke.open_media(path):
            self.say(tr("File mancante: {}", item.song.label))
            self.play_next()
            return
        self._queue_mode = True
        self._now_item = item
        self.now_label.setText(f"{item.singer + ': ' if item.singer else ''}{item.song.label}")

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli un brano"), "", tr("Brani karaoke ({});;Tutti i file (*)", FILTER))
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        if classify(path) is None or not Path(path).is_file():
            QMessageBox.warning(self, tr("Brano"), tr("Formato non supportato o file mancante."))
            return False
        self._put_back()
        self._start_token += 1
        self._queue_mode = False
        self._now_item = None
        self._set_tempo(0, 100)
        self.karaoke.open_media(path)
        self.now_label.setText(Path(path).name)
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
        d = self.player.duration()
        if d > 0 and not self.pos_slider.isSliderDown():
            self.pos_slider.setValue(int(1000 * self.player.position() / d))
        self.time_label.setText(f"{_mmss(self.player.position() if d > 0 else 0)} / {_mmss(max(d, 0))}")
        self._update_party()
        self._offer_update()
        self._keep_awake(self.party.isVisible() or (self.karaoke.kind is not None and self.player.is_playing()))
        if self.mic is not None and self.mic.lost:  # un microfono scollegato: si riparte con gli altri
            self._stop_mic()
            self._sync_mic()
        if self.timing_dialog is not None:
            return
        if self.karaoke.kind is not None and self.player.failed:
            self._song_failed()
        elif not self._queue_mode and self.karaoke.kind is not None and self.player.finished():
            self._idle(tr("Scegli un brano dalla console"))  # finito un file aperto a mano
        elif self._queue_mode and self.player.finished():
            if self.party_paused:
                if not self._pause_shown:
                    self._pause_shown = True
                    self.karaoke.show_interstitial(tr("Pausa serata\nSi riparte tra poco"))
            else:
                self.play_next()  # il brano è finito: avanti col prossimo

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
        self.party.close()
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
