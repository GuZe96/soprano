"""Finestra karaoke: striscia di carta con due righe colorate a tempo, chi canta, chi viene dopo, conto alla rovescia."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from karaoke.lyrics.lrc import EMPTY, CursorState, Line
from karaoke.ui.lyrics_bg import ANIMATED, paint_background
from karaoke.ui.looks import TAPE_STRIPES, fit, singer_font, stage_brush
from karaoke.ui.theme import DEFAULT, INK, Theme, get, text_font, title_font

# colori di riempimento per voce: 1 = M, 2 = F, 3 = insieme (0 = colore del tema); leggibili sulla carta
VOICE_FILL = {1: QColor("#0b5fc4"), 2: QColor("#c2187a"), 3: QColor("#0f7a3c")}
VOICE_FILL_DARK = {1: QColor("#6fe0ff"), 2: QColor("#ff9ccf"), 3: QColor("#7dff8c")}  # sul blu, senza striscia
CASES = {"normale": "Come nel testo", "maiuscolo": "TUTTO MAIUSCOLO", "minuscolo": "tutto minuscolo"}


class LyricsView(QWidget):
    def __init__(self, parent=None, overlay: bool = False):
        super().__init__(parent)
        self.overlay = overlay  # sopra un video: sfondo trasparente, solo le due righe in basso con una fascia scura
        self._state: CursorState = EMPTY
        self._progress = 0.0
        self._message = ""
        self._title = ""
        self._singer = self._next = ""
        self.case = "normale"
        self.set_theme(get(DEFAULT))
        self.setMinimumSize(320, 180)
        self.bg_mode = "aurora"
        self._bg_image: QPixmap | None = None
        self._t0 = time.monotonic()
        self._anim = QTimer(self)
        self._anim.setInterval(40)
        self._anim.timeout.connect(self.update)
        if overlay:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_state(self, state: CursorState, progress: float) -> None:
        self._state, self._progress = state, min(max(progress, 0.0), 1.0)
        self.update()

    def set_background(self, mode: str, image_path: str = "") -> None:
        self.bg_mode = mode
        pix = QPixmap(image_path) if image_path else QPixmap()
        self._bg_image = pix if not pix.isNull() else None
        self._sync_anim()
        self.update()

    def _sync_anim(self) -> None:
        if self.bg_mode in ANIMATED and not self.overlay and self.isVisible():
            self._anim.start()
        else:
            self._anim.stop()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._sync_anim()

    def hideEvent(self, ev) -> None:
        self._anim.stop()
        super().hideEvent(ev)

    def set_theme(self, t: Theme) -> None:
        self.theme, self.fill = t, QColor(t.sung or t.accent)
        self.update()

    def set_case(self, case: str) -> None:
        self.case = case
        self.update()

    def cased(self, text: str) -> str:
        return text.upper() if self.case == "maiuscolo" else text.lower() if self.case == "minuscolo" else text

    def set_people(self, singer: str, following: str) -> None:
        """Chi canta (in alto) e chi viene dopo (in basso)."""
        if (singer, following) != (self._singer, self._next):
            self._singer, self._next = singer, following
            self.update()

    def message(self) -> str:
        return self._message

    def set_message(self, text: str) -> None:
        self._message = text
        self.update()

    def set_title(self, title: str) -> None:
        self._title = title
        self.update()

    # --- disegno ---
    def _fit_font(self, text: str, base_px: float, max_w: float) -> QFont:
        return fit(lambda px: title_font(px, self.theme), text, base_px, max_w)

    def _draw_line(self, p: QPainter, line: Line, fills, cy: float, base_px: float, waiting: bool = False) -> None:
        """waiting: la riga non è ancora cominciata, resta in grigio."""
        w = self.width()
        words = [self.cased(wd.text) for wd in line.words]
        f = self._fit_font(" ".join(words), base_px, w * 0.92)
        p.setFont(f)
        fm = QFontMetricsF(f)
        space = fm.horizontalAdvance(" ")
        widths = [fm.horizontalAdvance(text) for text in words]
        x = (w - (sum(widths) + space * (len(widths) - 1))) / 2
        base = cy + fm.ascent() / 2 - fm.descent() / 2
        t = self.theme
        fill_color = (VOICE_FILL if t.band else VOICE_FILL_DARK).get(line.voice, self.fill)
        for text, ww, fill in zip(words, widths, fills):
            p.setPen(QColor(t.waiting if waiting else t.lyric))
            p.drawText(int(x), int(base), text)
            if fill > 0:
                p.save()
                if t.look in ("book", "tele"):  # la parola cantata è evidenziata, non colorata: giallo su bianco non si distingue
                    done = QRectF(x - space * 0.2, cy - fm.height() / 2, (ww + space * 0.4) * fill, fm.height())
                    p.fillRect(done, fill_color)
                    p.setClipRect(done)
                    p.setPen(QColor(t.on_accent))
                else:
                    p.setClipRect(QRectF(x, cy - fm.height(), ww * fill, fm.height() * 2))
                    p.setPen(fill_color)
                p.drawText(int(x), int(base), text)
                p.restore()
            x += ww + space

    def _band(self, p: QPainter, top: float, height: float) -> None:
        """Striscia da un bordo all'altro sotto il testo. Le grafiche senza striscia ce l'hanno solo sopra video e immagini."""
        t, w, edge = self.theme, self.width(), self.height() * 0.018
        if not t.band:
            if self.overlay or self._on_image():
                p.fillRect(QRectF(0, top, w, height), QColor(t.cab))
            return
        if t.look == "tape":
            for i, color in enumerate(TAPE_STRIPES[0]):
                p.fillRect(QRectF(0, top - edge * (3 - i), w, edge + 1), QColor(color))
        elif t.look == "juke":
            p.fillRect(QRectF(0, top - edge, w, height + 2 * edge), QColor(t.side))
        p.fillRect(QRectF(0, top, w, height), QColor(t.paper))

    def _on_image(self) -> bool:
        return self.bg_mode == "immagine" and self._bg_image is not None

    def _draw_lyrics(self, p: QPainter, st: CursorState, top: float, height: float, px: float) -> None:
        self._band(p, top, height)
        self._draw_line(p, st.top, st.top_fills, top + height * 0.29, px)
        if st.bottom is not None:
            started = not st.top_fills or st.top_fills[-1] >= 1
            self._draw_line(p, st.bottom, st.bottom_fills, top + height * 0.71, px, waiting=not started)

    def _draw_countdown(self, p: QPainter, n: int, cy: float, size: float) -> None:
        box = QRectF(self.width() / 2 - size / 2, cy - size / 2, size, size)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(INK))
        p.drawEllipse(box)
        p.setPen(QColor("#ffffff"))
        p.setFont(title_font(size * 0.56, self.theme))
        p.drawText(box, Qt.AlignCenter, str(n))

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        h, w, st = self.height(), self.width(), self._state
        if self.overlay:
            if st.main is not None:
                self._draw_lyrics(p, st, h * 0.385, h * 0.23, h * 0.07)
                if st.countdown is not None:
                    self._draw_countdown(p, st.countdown, h * 0.27, h * 0.13)
            p.end()
            return
        t = self.theme
        paint_background(p, w, h, self.bg_mode, time.monotonic() - self._t0, stage_brush(t, w),
                         QColor(t.side if t.look == "post" else t.cab), QColor(t.on_cab_mark), self._bg_image)
        top, height = h * 0.29, h * 0.42
        if st.main is not None:
            self._draw_lyrics(p, st, top, height, h * 0.115)
        elif self._message:
            self._band(p, top, height)
            lines = self._message.split("\n")
            step = height / len(lines)
            p.setPen(QColor(t.lyric))
            for i, text in enumerate(lines):
                p.setFont(self._fit_font(text, h * 0.11, w * 0.92))
                p.drawText(QRectF(0, top + step * i, w, step), Qt.AlignCenter, text)
        m = w * 0.04
        half = w / 2 - m * 1.5
        p.setPen(QColor("#ffffff" if self._on_image() else t.on_cab))  # l'immagine è scurita
        if self._singer:
            p.setFont(fit(singer_font(t), self._singer, h * 0.085, half))
            p.drawText(QRectF(m, h * 0.06, half, h * 0.14), Qt.AlignLeft | Qt.AlignVCenter, self._singer)
        if self._title:
            p.setFont(text_font(h * 0.036, True, t))
            p.drawText(QRectF(w - m - half, h * 0.06, half, h * 0.14),
                       Qt.AlignRight | Qt.AlignVCenter | Qt.TextWordWrap, self._title)
        if self._next:
            p.setFont(text_font(h * 0.04, True, t))
            p.drawText(QRectF(m, h * 0.80, w - 2 * m, h * 0.08), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(self._next, Qt.ElideRight, int(w - 2 * m)))
        if st.main is not None and st.countdown is not None:
            self._draw_countdown(p, st.countdown, h * 0.15, h * 0.17)
        bar_h = max(6, int(h * 0.016))
        p.fillRect(QRectF(0, h - bar_h, w, bar_h), QColor(t.well))
        p.fillRect(QRectF(0, h - bar_h, w * self._progress, bar_h),
                   QColor(t.side if t.look == "juke" else t.accent))
        p.end()
