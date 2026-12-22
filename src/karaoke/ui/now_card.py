"""Chi ha il microfono (o il prossimo) e il brano: qui il juke-box, le altre grafiche in looks.py."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QWidget

from karaoke.ui.branding import draw_mic
from karaoke.ui.looks import line, paint_now, wrapped
from karaoke.ui.theme import DEFAULT, Theme, fitted, get, text_font

MIC_TAIL = (92, 262)  # da dove esce il filo, che continua nel pannello
SMALL = 0.78  # sugli schermi bassi il disegno si rimpicciolisce, così sotto resta posto per la coda


class NowCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get(DEFAULT)
        self.caption = self.singer = self.title = ""
        self._angle = 0.0
        self.scale = 1.0
        self.simple = False
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._turn)
        self.set_theme(self.theme)

    def set_theme(self, t: Theme) -> None:
        self.theme = t
        self.setFixedHeight(154 if self.simple else int((292 if t.look == "juke" else 318) * self.scale))
        self.update()

    def set_small(self, small: bool) -> None:
        if small != (self.scale < 1):
            self.scale = SMALL if small else 1.0
            self.set_theme(self.theme)

    def set_content(self, caption: str, singer: str, title: str) -> None:
        if (caption, singer, title) != (self.caption, self.singer, self.title):
            self.caption, self.singer, self.title = caption, singer, title
            self.setAccessibleName(f"{caption}: {singer} {title}")
            self.update()

    def set_active(self, on: bool) -> None:
        # con le animazioni spente in Windows le bobine restano ferme
        on = on and self.theme.look == "tape" and not self.simple and self.style().styleHint(QStyle.SH_Widget_Animation_Duration, None, self) > 0
        if on != self._timer.isActive():
            self._timer.start() if on else self._timer.stop()

    def _turn(self) -> None:
        self._angle += 4
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.simple:
            self._paint_simple(p)
            return
        p.scale(self.scale, self.scale)
        w, t = self.width() / self.scale, self.theme
        if t.look != "juke":
            paint_now(p, w, self.height() / self.scale, t, self.caption, self.singer, self.title, self._angle)
            return
        draw_mic(p, *MIC_TAIL, 3.45, -14, t.on_cab, t.on_cab_mark, t.accent)
        x, tw = 28, w - 56
        p.setPen(QColor(t.on_cab))
        p.setFont(text_font(17, True))
        line(p, QRectF(x, 22, tw, 24), self.caption)
        p.setFont(fitted(self.singer, 88, tw, t, low=30))
        line(p, QRectF(x - 2, 44, tw + 2, 94), self.singer)
        artist, _, song = self.title.partition(" - ")
        p.setFont(fitted(song or self.title, 21, 226, t, low=14))
        line(p, QRectF(x, 140, 226, 28), song or self.title)
        if song:
            p.setFont(text_font(17))
            line(p, QRectF(x, 167, 190, 24), artist)

    def _paint_simple(self, p: QPainter) -> None:
        t, w = self.theme, self.width() - 44
        p.setPen(QColor(t.on_panel))
        p.setFont(text_font(16, True, t))
        line(p, QRectF(22, 18, w, 24), self.caption)
        p.setFont(fitted(self.singer, 28, w * 1.7, t, low=22))
        used = wrapped(p, QRectF(22, 46, w, 72), self.singer)  # una o due righe
        p.setFont(text_font(17, t=t))
        line(p, QRectF(22, 48 + used, w, 24), self.title)
