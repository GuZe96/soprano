"""Quello che si vede in TV: a chi tocca, il testo che si canta, l'assolo, il microfono libero. Un filo solo, dal logo alla sala.

Si disegna su un foglio alto 720 e lo si ingrandisce quanto lo schermo. Sopra un video resta solo il testo.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QStyle, QWidget

from karaoke.i18n import tr
from karaoke.lyrics.lrc import EMPTY, CursorState, Line
from karaoke.ui.branding import curls, draw_cable, draw_mic
from karaoke.ui.looks import TAPE_STRIPES, line, stage_brush
from karaoke.ui.qr_widget import qr_matrix
from karaoke.ui.song_bar import paint_bar
from karaoke.ui.theme import DEFAULT, Theme, fitted, get

# colori di riempimento per voce: 1 = M, 2 = F, 3 = insieme (0 = colore del tema); leggibili sulla carta
VOICE_FILL = {1: QColor("#0b5fc4"), 2: QColor("#c2187a"), 3: QColor("#0f7a3c")}
VOICE_FILL_DARK = {1: QColor("#6fe0ff"), 2: QColor("#ff9ccf"), 3: QColor("#7dff8c")}  # sul blu, senza striscia
CASES = {"normale": "Come nel testo", "maiuscolo": "TUTTO MAIUSCOLO", "minuscolo": "tutto minuscolo"}
M = 52  # margine del foglio
READY = 3.0  # negli ultimi secondi dell'assolo torna il testo grande e il microfono si avvicina
SLIDE = 0.18  # quanto ci mette una riga a salire al posto di quella finita (s)
STILL = 30  # dopo tanti quadri uguali (in pausa) non si ridisegna più: righe e microfono sono già arrivati al loro posto
VIDEO_COUNT = 5  # sopra un video il conto alla rovescia parte da qui


@dataclass(frozen=True)
class Label:
    """L'etichetta di una canzone."""
    code: str
    title: str
    artist: str = ""


@dataclass(frozen=True)
class Call:
    """«Tocca a»: chi è il prossimo. seconds: quando parte da sola (None = aspetta); voice: basta cantare per partire."""
    singer: str
    song: Label
    seconds: int | None = None
    voice: bool = False


class LyricsView(QWidget):
    def __init__(self, parent=None, overlay: bool = False):
        super().__init__(parent)
        self.overlay = overlay  # sopra un video: sfondo trasparente, solo le due righe
        self._state: CursorState = EMPTY
        self._pos = self._dur = 0.0
        self._still = 0  # quante volte di fila non è cambiato niente
        self._message = ""
        self._singer = self._next = ""
        self.song: Label | None = None
        self.parts: list[tuple[float, float]] = []
        self.call: Call | None = None
        self.free = False  # nessuno canta
        self.phone_url, self.picks = "", []  # sul «microfono libero»: il QR e qualche canzone da cui cominciare
        self._was: tuple[Line | None, float] = (None, 0.0)  # riga di prima, e quando ha lasciato il posto
        self._mic_x: float | None = None
        self.case = "normale"
        self.set_theme(get(DEFAULT))
        self.setMinimumSize(320, 180)
        self._image: QPixmap | None = None
        self._scaled: QPixmap | None = None
        if overlay:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    # --- cosa mostrare ---
    def set_state(self, state: CursorState, pos: float = 0.0, dur: float = 0.0) -> None:
        if state.main is not self._state.main and self._moves():
            self._was = (self._state.main, time.monotonic())
        self._still = self._still + 1 if (state, pos, dur) == (self._state, self._pos, self._dur) else 0
        self._state, self._pos, self._dur = state, pos, dur
        if self._still < STILL:
            self.update()

    def _moves(self) -> bool:
        """Con le animazioni spente in Windows le righe cambiano di colpo."""
        return self.style().styleHint(QStyle.SH_Widget_Animation_Duration, None, self) > 0

    def set_background(self, image_path: str = "") -> None:
        pix = QPixmap(image_path) if image_path else QPixmap()
        self._image, self._scaled = pix if not pix.isNull() else None, None
        self.update()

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

    def set_call(self, call: Call | None) -> None:
        if call != self.call:
            self.call = call
            self.update()

    def set_free(self, on: bool, url: str = "", picks: list[Label] | None = None) -> None:
        new = (on, url, picks or [])
        if new != (self.free, self.phone_url, self.picks):
            self.free, self.phone_url, self.picks = new
            self.update()

    def message(self) -> str:
        return self._message

    def set_message(self, text: str) -> None:
        self._message = text
        self.update()

    # --- pezzi ---
    def _words(self, p: QPainter, ln: Line, fills, x: float, cy: float, px: float, max_w: float, color: QColor | None = None) -> float:
        """Una riga con le parole che si riempiono. color: la riga non è ancora cominciata. Ritorna fin dove si è cantato."""
        words = [self.cased(w.text) for w in ln.words]
        f = fitted(" ".join(words), px, max_w, self.theme)
        p.setFont(f)
        fm, t, reached = QFontMetricsF(f), self.theme, x
        space, base = fm.horizontalAdvance(" "), cy + (fm.ascent() - fm.descent()) / 2
        if self.overlay:  # sul video al centro, come i sottotitoli
            x += (max_w - fm.horizontalAdvance(" ".join(words))) / 2
        sung = (VOICE_FILL if t.band else VOICE_FILL_DARK).get(ln.voice, self.fill)
        for text, fill in zip(words, fills):
            w = fm.horizontalAdvance(text)
            p.setPen(color or QColor(t.lyric))
            p.drawText(QPointF(x, base), text)
            if fill > 0 and color is None:
                p.save()
                if t.look in ("book", "tele"):  # la parola cantata è evidenziata, non colorata: giallo su bianco non si distingue
                    done = QRectF(x - space * 0.2, cy - fm.height() / 2, (w + space * 0.4) * fill, fm.height())
                    p.fillRect(done, sung)
                    p.setClipRect(done, Qt.IntersectClip)
                    p.setPen(QColor(t.on_accent))
                else:
                    p.setClipRect(QRectF(x, cy - fm.height(), w * fill, fm.height() * 2), Qt.IntersectClip)
                    p.setPen(sung)
                p.drawText(QPointF(x, base), text)
                p.restore()
                reached = x + w * fill
            x += w + space
        return reached

    def _band(self, p: QPainter, w: float, top: float, height: float) -> None:
        """Striscia da un bordo all'altro sotto il testo. Le grafiche senza striscia ce l'hanno solo sopra video e immagini."""
        t = self.theme
        if not t.band:
            if self.overlay or self._image is not None:
                p.fillRect(QRectF(0, top, w, height), QColor(t.cab))
            return
        if t.look == "tape":
            for i, color in enumerate(TAPE_STRIPES[0]):
                p.fillRect(QRectF(0, top - 12 * (3 - i), w, 13), QColor(color))
        p.fillRect(QRectF(0, top, w, height), QColor(t.paper))

    def _two_lines(self, p: QPainter, st: CursorState, w: float, top: float, height: float, px: float) -> float:
        """La riga che si canta e sotto quella dopo, già da leggere. Ritorna fin dove si è cantato."""
        self._band(p, w, top, height)
        p.save()
        p.setClipRect(QRectF(0, top, w, height))
        up, down, room = top + height * 0.29, top + height * 0.71, w - 2 * M
        old, when = self._was
        late = 1 - min((time.monotonic() - when) / SLIDE, 1.0) if old is not None else 0.0
        push = (down - up) * late * late  # le righe salgono rallentando
        grey = QColor(self.theme.waiting)
        reached = self._words(p, st.main, st.fills, M, up + push, px, room, grey if st.wait else None)
        if st.upcoming is not None:
            self._words(p, st.upcoming, (0.0,) * len(st.upcoming.words), M, down + push, px, room, grey)
        p.restore()
        return reached

    def _label(self, p: QPainter, r: QRectF, s: Label) -> None:
        t, tab = self.theme, r.height() * 0.78 if s.code else 0
        p.fillRect(r, QColor(t.paper))
        p.fillRect(QRectF(r.left(), r.top(), tab, r.height()), QColor(t.ink))
        p.setPen(QColor(t.paper))
        p.setFont(fitted(s.code, r.height() * 0.36, max(tab - 10, 1), t))
        p.drawText(QRectF(r.left(), r.top(), tab, r.height()), Qt.AlignCenter, s.code)
        x, w, band = r.left() + tab, r.width() - tab, r.height() * 0.36
        p.setPen(QColor(t.ink))
        head = QRectF(x + 12, r.top(), w - 24, r.height() - band if s.artist else r.height())
        p.setFont(fitted(s.title, r.height() * 0.3, head.width(), t))
        line(p, head, s.title, Qt.AlignHCenter)
        if s.artist:
            for y in (r.bottom() - band - 3, r.bottom() - 6):
                p.fillRect(QRectF(x, y, w, 3), QColor(t.accent))
            p.setFont(fitted(s.artist, r.height() * 0.19, head.width(), t, "text"))
            line(p, QRectF(x + 12, r.bottom() - band, w - 24, band - 6), s.artist, Qt.AlignHCenter)

    def _put(self, p: QPainter, r: QRectF, text: str, px: float, align=Qt.AlignLeft, kind: str = "title") -> None:
        p.setFont(fitted(text, px, r.width(), self.theme, kind, low=px * 0.4))
        line(p, r, text, align)

    def _mic(self, p: QPainter, x: float, y: float, k: float, angle: float) -> None:
        t = self.theme
        draw_mic(p, x, y, k, angle, self._ink.name(), "#ffffff" if t.look == "post" else t.on_cab_mark, t.accent)

    # --- disegno ---
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        t = self.theme
        self._ink = QColor("#ffffff" if self._image is not None else t.on_cab)  # l'immagine è scurita
        if not self.overlay:
            p.fillRect(self.rect(), stage_brush(t, self.width()))
            if self._image is not None:
                if self._scaled is None or self._scaled.size() != self.size():
                    s = self._image.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                    self._scaled = s.copy((s.width() - self.width()) // 2, (s.height() - self.height()) // 2, self.width(), self.height())
                p.drawPixmap(0, 0, self._scaled)
                p.fillRect(self.rect(), QColor(0, 0, 0, 120))  # scurisce: il testo deve restare leggibile
        k = min(self.height() / 720, self.width() / 960)
        p.scale(k, k)
        w, h, st = self.width() / k, self.height() / k, self._state
        p.setPen(self._ink)
        if self.overlay:
            if st.main is not None and not st.over:
                self._two_lines(p, st, w, h * 0.385, h * 0.23, 52)
                if st.wait is not None and st.wait <= VIDEO_COUNT:
                    self._count(p, w / 2, h * 0.29, math.ceil(st.wait))
        elif self.call is not None:
            self._paint_call(p, w, h, self.call)
        elif self.free:
            self._paint_free(p, w, h)
        elif st.main is None and not self._message:
            pass
        elif st.main is not None and (st.over or (st.wait is not None and st.wait > READY)):
            self._paint_solo(p, w, h, st)
        else:
            self._paint_song(p, w, h, st)
        p.end()

    def _count(self, p: QPainter, x: float, y: float, n: int) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#141414"))
        p.drawEllipse(QPointF(x, y), 47, 47)
        p.setPen(QColor("#ffffff"))
        p.setFont(fitted(str(n), 56, 80, self.theme))
        p.drawText(QRectF(x - 47, y - 47, 94, 94), Qt.AlignCenter, str(n))

    def _head(self, p: QPainter, w: float) -> None:
        """In alto: chi canta e l'etichetta della canzone."""
        if self.song is not None:
            self._label(p, QRectF(w - M - 360, 34, 360, 108), self.song)
        p.setPen(self._ink)
        self._put(p, QRectF(M, 30, w - 2 * M - 400, 92), self._singer, 76, kind="singer")

    def _foot(self, p: QPainter, w: float, h: float) -> None:
        """In basso: dove si canta, dove siamo, chi viene dopo."""
        if self._dur > 0:
            dim = QColor(self._ink)
            dim.setAlpha(110)
            mark = QColor("#ffffff" if self.theme.look == "post" else self.theme.on_cab_mark)
            paint_bar(p, QRectF(M, h - 128, w - 2 * M, 34), [(a / self._dur, b / self._dur) for a, b in self.parts],
                      self._pos / self._dur, self._ink, dim, mark)
        p.setPen(self._ink)
        self._put(p, QRectF(M, h - 76, w - 2 * M, 44), self._next, 30, kind="text")

    def _paint_song(self, p: QPainter, w: float, h: float, st: CursorState) -> None:
        self._head(p, w)
        top, height = h / 2 - 124, 316.0
        if st.main is None:  # niente testo: si dice perché
            self._band(p, w, top, height)
            rows = self._message.split("\n")
            p.setPen(QColor(self.theme.lyric))
            for i, text in enumerate(rows):
                self._put(p, QRectF(M, top + height / len(rows) * i, w - 2 * M, height / len(rows)), text, 64, Qt.AlignHCenter)
            self._foot(p, w, h)
            return
        reached = self._two_lines(p, st, w, top, height, 92)
        if st.wait is not None:  # l'attacco è vicino: il microfono arriva da sinistra proprio in tempo
            reached = M - st.wait * 120
        x = self._mic_x
        self._mic_x = reached if x is None or not self._moves() or abs(reached - x) > w else x + (reached - x) * 0.4
        k, a = 3.05, math.radians(5)
        tail = QPointF(self._mic_x - 74 * k * math.cos(a), top - 39 + 74 * k * math.sin(a))
        wire = QPainterPath(QPointF(-40, tail.y() - 34))
        for i in range(-40, int(tail.x()), 12):
            near = min((tail.x() - i) / 330, 1.0)
            wire.lineTo(i, tail.y() - 17 * (1 - math.cos(near * math.pi)) + 26 * math.sin((tail.x() - i) / 105) * near)
        wire.lineTo(tail)
        if tail.x() > -40:
            draw_cable(p, wire, self._ink, 12)
        self._mic(p, tail.x(), tail.y(), k, -5)
        if st.wait is not None:
            p.setPen(self._ink)
            self._put(p, QRectF(M, top - 100, 120, 84), str(math.ceil(st.wait)), 76)
        self._foot(p, w, h)

    def _paint_solo(self, p: QPainter, w: float, h: float, st: CursorState) -> None:
        """Ogni secondo che passa il filo perde una spira. Alla fine del brano è teso: applausi."""
        self._mic_x = None
        left = 0 if st.over else math.ceil(st.wait)
        if st.over:
            text = tr("Applausi per {}", self._singer) if self._singer else tr("Applausi")
            self._put(p, QRectF(M, 34, w - 2 * M, 92), text, 76)
        else:
            self._put(p, QRectF(M, 34, w / 2 - M, 92), tr("Intro") if st.intro else tr("Assolo"), 76)
            self._put(p, QRectF(w / 2, 34, w / 2 - M, 92), tr("{} secondi", left), 76, Qt.AlignRight)
        mid, n = h / 2 - 30, min(left, int((w - 470) / 54))
        wire = QPainterPath(QPointF(-20, mid))
        wire.lineTo(64, mid)
        end = curls(wire, 64, mid, n, 54, 62) if n else QPointF(64, mid)
        wire.lineTo(end.x() + 40, mid)
        draw_cable(p, wire, self._ink, 13)
        self._mic(p, end.x() + 34, mid, 4.1, 0)
        if not st.over:
            self._band(p, w, h / 2 + 60, 140)
            self._words(p, st.main, st.fills, M, h / 2 + 130, 88, w - 2 * M, QColor(self.theme.waiting))
        self._foot(p, w, h)

    def _paint_call(self, p: QPainter, w: float, h: float, c: Call) -> None:
        self._mic_x = None
        self._mic(p, w + 16, h - 56, 8.5, 196)
        p.setPen(self._ink)
        self._put(p, QRectF(M, 36, w - 2 * M, 64), tr("Tocca a") if c.singer else tr("Adesso"), 52)
        self._put(p, QRectF(M - 6, 92, w - 2 * M + 6, 240), c.singer or c.song.title, 214, kind="singer")
        self._label(p, QRectF(M, h - 348, min(480, w / 2), 168), c.song)
        p.setPen(self._ink)
        first = tr("Parte appena canti nel microfono.") if c.voice else ""
        then = "" if c.seconds is None else tr("Da sola, fra {} secondi.", c.seconds)
        for i, text in enumerate(filter(None, (first, then))):
            self._put(p, QRectF(M, h - 146 + 46 * i, w * 0.44, 46), text, 34, kind="title" if i == 0 else "text")

    def _paint_free(self, p: QPainter, w: float, h: float) -> None:
        self._mic_x = None
        side = 392.0
        room, x = w - side - 3 * M, w - M - side
        for i, text in enumerate((tr("Il microfono"), tr("è libero"))):
            self._put(p, QRectF(M - 6, 36 + 132 * i, room, 140), text, 128)
        y = h - 154
        wire = QPainterPath(QPointF(-20, y + 74))
        wire.cubicTo(90, y + 134, 130, y - 26, 210, y - 6)
        wire.cubicTo(290, y + 14, 250, y + 74, 334, y)
        draw_cable(p, wire, self._ink, 15)
        self._mic(p, 334, y, 5, -30)
        p.setPen(self._ink)
        y, more, px = 52.0, 8, 34
        if self.phone_url:
            self._qr(p, QRectF(x, y, side, side))
            p.setPen(self._ink)
            self._put(p, QRectF(x, y + side + 14, side, 44), tr("Inquadra, scegli, canta"), 34)
            y, more, px = y + side + 74, 3, 24
        if self.picks:
            step = px * 1.42
            self._put(p, QRectF(x, y, side, step), tr("Per cominciare"), px)
            mark = QColor(self._ink if self.theme.look == "post" else self.theme.on_cab_mark)
            for i, s in enumerate(self.picks[:more]):
                top = y + step * (i + 1.15)
                p.setPen(mark)
                self._put(p, QRectF(x, top, px * 2.6, step), s.code, px)
                p.setPen(self._ink)
                self._put(p, QRectF(x + px * 2.8, top, side - px * 2.8, step), s.title, px, kind="text")

    def _qr(self, p: QPainter, r: QRectF) -> None:
        m = qr_matrix(self.phone_url)
        p.fillRect(r, QColor("#ffffff"))
        cell = r.width() / (len(m) + 6)
        p.setRenderHint(QPainter.Antialiasing, False)
        for i, row in enumerate(m):
            for j, on in enumerate(row):
                if on:
                    p.fillRect(QRectF(r.left() + (j + 3) * cell, r.top() + (i + 3) * cell, cell + 0.6, cell + 0.6), QColor("#111111"))
        p.setRenderHint(QPainter.Antialiasing)
