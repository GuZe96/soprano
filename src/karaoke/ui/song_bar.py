"""La barra del brano: pieni dove si canta, linea sottile in intro, assoli e coda. In console si trascina, in TV si guarda."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSlider, QStyle

from karaoke.i18n import tr


def paint_bar(p: QPainter, r: QRectF, parts, at: float, done: QColor, todo: QColor, hand: QColor) -> None:
    """parts: tratti cantati, in frazioni del brano (0..1); at: dove siamo."""
    x = lambda f: r.left() + r.width() * min(max(f, 0.0), 1.0)  # noqa: E731
    thin = QRectF(r.left(), r.center().y() - r.height() * 0.1, r.width(), r.height() * 0.2)
    p.fillRect(thin, todo)
    p.fillRect(QRectF(thin.left(), thin.top(), x(at) - thin.left(), thin.height()), done)
    for a, b in parts:
        for lo, hi, color in ((a, min(b, at), done), (max(a, at), b, todo)):
            if hi > lo:
                p.fillRect(QRectF(x(lo), r.top(), x(hi) - x(lo), r.height()), color)
    w = max(4.0, r.height() * 0.18)
    p.fillRect(QRectF(x(at) - w / 2, r.top() - r.height() * 0.24, w, r.height() * 1.48), hand)


class SongBar(QSlider):
    """Uno slider da 0 a 1000, disegnato a mano: tastiera e lettori di schermo funzionano come sempre."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.setRange(0, 1000)
        self.setAccessibleName(tr("Posizione nel brano"))
        self.setMinimumHeight(38)
        self.parts: list[tuple[float, float]] = []
        self.colors = ("#ffffff", "#7d7a74", "#8fd8ea")

    def set_parts(self, parts, seconds: float) -> None:
        parts = [(a / seconds, b / seconds) for a, b in parts] if seconds > 0 else []
        if parts != self.parts:
            self.parts = parts
            self.update()

    def set_colors(self, done: str, todo: str, hand: str) -> None:
        self.colors = (done, todo, hand)
        self.update()

    def _at(self, ev) -> int:
        return QStyle.sliderValueFromPosition(0, self.maximum(), int(ev.position().x()) - 4, max(self.width() - 8, 1))

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:  # si va dove si clicca, non un passo alla volta
            self.setSliderDown(True)
            self.setValue(self._at(ev))

    def mouseMoveEvent(self, ev) -> None:
        if self.isSliderDown():
            self.setValue(self._at(ev))

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.setSliderDown(False)  # avvisa con sliderReleased

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(4, self.height() / 2 - 12, -4, 12 - self.height() / 2)
        paint_bar(p, r, self.parts, self.value() / 1000, *map(QColor, self.colors))
        if self.hasFocus():
            p.setPen(QColor(self.colors[2]))
            p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -1.5, -1.5))
