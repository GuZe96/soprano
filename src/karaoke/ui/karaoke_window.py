"""Finestra della TV: a chi tocca, testo a tempo (audio+LRC), video (MP4/MKV/WEBM) o CD+G, microfono libero."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QStackedLayout, QWidget

from karaoke.i18n import tr
from karaoke.lyrics.lrc import EMPTY, LyricsCursor, alternate_voices, parse_lrc, sung_parts
from karaoke.lyrics.media import MediaKind, classify, find_cdg, find_lrc, read_text_guess
from karaoke.player.base import Player
from karaoke.player.cdg import CdgDecoder
from karaoke.ui.branding import NAME
from karaoke.ui.cdg_view import CdgView
from karaoke.ui.lyrics_view import Call, Label, LyricsView

TICK_MS = 33


def screen_id(s) -> str:
    return f"{s.name()} {s.serialNumber()}"  # due schermi uguali hanno lo stesso nome


def pick_screen(screens, primary, wanted: str):
    """Quello scelto nelle impostazioni; se non c'è, il primo che non è il principale (di solito la TV)."""
    return (next((s for s in screens if screen_id(s) == wanted), None)
            or next((s for s in screens if s is not primary), None))


class LyricsOverlay(QWidget):
    """Finestra trasparente sopra il video (il video è una finestra nativa: un widget normale ci finirebbe sotto)."""

    def __init__(self, owner: QWidget):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)  # sta sopra a owner, non a tutto
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.view = LyricsView(self, overlay=True)
        self.view.setMinimumSize(0, 0)
        self._owner = owner

    def follow(self) -> None:
        o = self._owner
        self.setGeometry(o.mapToGlobal(o.rect().topLeft()).x(), o.mapToGlobal(o.rect().topLeft()).y(),
                         o.width(), o.height())
        self.view.setGeometry(0, 0, o.width(), o.height())


class KaraokeWindow(QWidget):
    media_changed = Signal(str)
    key_toggle = Signal()
    visibility_changed = Signal(bool)  # aperta/chiusa: per il pulsante della console

    def __init__(self, player: Player, delay_ms: int = 0, parent=None):
        super().__init__(parent)
        self.setWindowTitle(NAME)
        self.resize(1280, 720)
        self.player = player
        self.delay_ms = delay_ms
        self.screen_name = ""  # schermo scelto nelle impostazioni (screen_id), vuoto = da sola
        self.duet_auto = False  # alterna i colori delle righe se il testo non ha M:/F:/D:
        self.cursor = LyricsCursor(parse_lrc(""))
        self.kind: MediaKind | None = None

        self.lyrics_view = LyricsView()
        self.video = QWidget()
        self.video.setAttribute(Qt.WA_NativeWindow, True)
        self.video.setStyleSheet("background:black")
        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.addWidget(self.lyrics_view)
        self._stack.addWidget(self.video)
        self.cdg_view = CdgView()
        self._stack.addWidget(self.cdg_view)
        self.cdg: CdgDecoder | None = None
        self.overlay = LyricsOverlay(self)
        self.lyrics_view.set_message(tr("Scegli un brano dalla console"))

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self.tick)
        self._timer.start()

    # --- brano ---
    def open_media(self, path: str | Path, song: Label | None = None) -> bool:
        path = Path(path)
        self.lyrics_view.set_call(None)
        self.lyrics_view.set_free(False)
        kind = classify(path)
        if kind is None or not path.is_file():
            self.lyrics_view.set_message(tr("File non supportato o mancante:\n{}", path.name))
            self._stack.setCurrentWidget(self.lyrics_view)
            return False
        self.cdg = None
        if kind is MediaKind.CDG:
            try:
                self.cdg = CdgDecoder(find_cdg(path).read_bytes())
            except OSError:  # file occupato: si sente almeno la musica
                kind = MediaKind.AUDIO
        self.kind = kind
        self.lyrics_view.song = song or Label("", path.stem)
        self.overlay.hide()  # può esserci ancora il testo del video di prima
        self.cursor = LyricsCursor(self._voices(self._read_lyrics(path)))
        self.lyrics_view.parts = sung_parts(self.cursor.lyrics)
        if kind is MediaKind.VIDEO:  # il testo è disegnato da noi (non i sottotitoli di mpv)
            self.overlay.view.set_state(EMPTY)
            self._stack.setCurrentWidget(self.video)
            self.video.winId()  # forza la finestra nativa
            self.player.load(str(path), video=True, wid=int(self.video.winId()))
        elif kind is MediaKind.CDG:
            self.cdg_view.clear()
            self._stack.setCurrentWidget(self.cdg_view)
            self.player.load(str(path), video=False)
        else:
            self.lyrics_view.set_message("" if self.cursor.lyrics else tr("Testo non trovato (manca il file .lrc)"))
            self._stack.setCurrentWidget(self.lyrics_view)
            self.player.load(str(path), video=False)
        self.media_changed.emit(path.name)
        return True

    def clear_lyrics(self) -> None:
        """Il testo è stato tolto mentre il brano suona."""
        self.cursor = LyricsCursor(parse_lrc(""))
        self.lyrics_view.parts = []
        self.lyrics_view.set_message(tr("Testo tolto"))

    @staticmethod
    def _read_lyrics(path: Path):
        lrc = find_lrc(path)
        try:
            return parse_lrc(read_text_guess(lrc) if lrc else "")
        except OSError:  # file occupato: il brano parte lo stesso
            return parse_lrc("")

    def _voices(self, lyrics):
        return alternate_voices(lyrics) if self.duet_auto else lyrics

    # --- ritardo testo ---
    def set_delay_ms(self, ms: int) -> None:
        self.delay_ms = ms

    def show_interstitial(self, text: str) -> None:
        """Nessun brano: un messaggio, o niente se poi si chiama show_call o show_free."""
        self.kind = None
        self.cdg = None
        self.overlay.hide()
        v = self.lyrics_view
        v.song, v.parts = None, []
        v.set_call(None)
        v.set_free(False)
        v.set_state(EMPTY)
        v.set_message(text)
        self._stack.setCurrentWidget(v)

    def show_call(self, call: Call) -> None:
        """A chi tocca, prima che parta la sua canzone."""
        if self.lyrics_view.call is None:
            self.show_interstitial("")
        self.lyrics_view.set_call(call)

    def tick(self) -> None:
        if self.kind is MediaKind.CDG and self.cdg is not None:
            self.cdg.render_to(self.player.position() - self.delay_ms / 1000.0)
            if self.cdg.changed:
                self.cdg.changed = False
                self.cdg_view.set_frame(self.cdg.frame_rgb())
            return
        if self.kind is MediaKind.VIDEO:
            show = bool(self.cursor.lyrics) and self.isVisible()
            if show != self.overlay.isVisible():
                self.overlay.setVisible(show)
                self.overlay.follow()
            if show:
                self.overlay.follow() if self.overlay.size() != self.size() else None
                pos = self.player.position()
                self.overlay.view.set_state(self.cursor.state(pos - self.delay_ms / 1000.0))
            return
        if self.kind is not MediaKind.AUDIO:
            return
        dur = self.player.duration()
        pos = self.player.position()
        state = self.cursor.state(pos - self.delay_ms / 1000.0) if self.cursor.lyrics else EMPTY
        self.lyrics_view.set_state(state, pos, dur)

    def moveEvent(self, ev) -> None:
        super().moveEvent(ev)
        if self.overlay.isVisible():
            self.overlay.follow()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        if self.overlay.isVisible():
            self.overlay.follow()

    def closeEvent(self, ev) -> None:
        # La X deve solo nascondere: se la finestra viene distrutta, mpv muore con lei.
        ev.ignore()
        self.hide()

    def hideEvent(self, ev) -> None:
        self.overlay.hide()
        super().hideEvent(ev)
        self.visibility_changed.emit(False)

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self.visibility_changed.emit(True)

    def set_background(self, image: str = "") -> None:
        self.lyrics_view.set_background(image)

    def set_theme(self, t) -> None:
        self.lyrics_view.set_theme(t)
        self.overlay.view.set_theme(t)

    def set_case(self, case: str) -> None:
        self.lyrics_view.set_case(case)
        self.overlay.view.set_case(case)

    def toggle_visible(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_on_best_screen()

    def changeEvent(self, ev) -> None:
        super().changeEvent(ev)
        if ev.type() == QEvent.WindowStateChange and self.overlay.isVisible():
            QTimer.singleShot(0, self.overlay.follow)

    # --- schermo ---
    def best_screen(self):
        return pick_screen(QGuiApplication.screens(), QGuiApplication.primaryScreen(), self.screen_name)

    def show_on_best_screen(self) -> None:
        screen = self.best_screen()
        if screen is not None:
            self.setScreen(screen)
            self.setGeometry(screen.geometry())
            self.showFullScreen()
        else:
            self.show()

    def keyPressEvent(self, ev: QKeyEvent) -> None:
        k = ev.key()
        if k == Qt.Key_Space:
            self.key_toggle.emit()  # ci pensa la console: può essere una pausa, o «si comincia» per chi è stato chiamato
        elif k == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif k == Qt.Key_Escape:
            self.showNormal() if self.isFullScreen() else self.hide()
        else:
            super().keyPressEvent(ev)
