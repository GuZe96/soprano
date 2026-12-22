"""L'elenco dei brani: le righe le disegna SongDelegate."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QModelIndex, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QListView, QListWidget

from karaoke.ui.delegates import SongDelegate
from karaoke.ui.looks import sing_rect
from karaoke.ui.theme import DEFAULT, Theme, get, title_font


class SongList(QListWidget):
    """Una riga del modello per brano, sempre: cambia solo come si disegnano."""
    sing = Signal()  # vista semplice: il tasto sulla riga, che è già quella scelta

    def __init__(self, wordless: Callable[[int], bool] = lambda _sid: False):
        """wordless: il brano (id) è solo audio e non ha un testo da mostrare."""
        super().__init__()
        self.setObjectName("tiles")
        self.wordless = wordless
        self.theme: Theme = get(DEFAULT)
        self._hint = ""  # da vuoto
        self._pressed = -1  # vista semplice: la riga del tasto premuto
        self.delegate = SongDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)

    @property
    def simple(self) -> bool:
        return self.delegate.simple

    def set_theme(self, t: Theme) -> None:
        self.theme = self.delegate.theme = t
        name = "sheet" if self.simple else "tiles"
        if name != self.objectName():  # un foglio solo, senza la vetrina intorno
            self.setObjectName(name)
            self.style().unpolish(self)
            self.style().polish(self)
            QApplication.sendEvent(self, QEvent(QEvent.StyleChange))  # senza, il margine resta quello di prima
        self.setViewportMargins(12 if t.look == "juke" and not self.simple else 0, 0, 0, 0)  # le etichette sotto il logo
        self.scheduleDelayedItemsLayout()
        self.updateGeometries()
        self.viewport().update()

    def set_busy(self, on: bool) -> None:
        if on != self.delegate.busy:
            self.delegate.busy = on
            self.viewport().update()

    def hint(self) -> str:
        return self._hint

    def set_hint(self, text: str) -> None:
        self._hint = text
        self.viewport().update()

    # ------------------------------------------------------------------ mouse
    def _button_at(self, ev) -> int:
        """Vista semplice: la riga di cui il mouse è sul tasto, o -1."""
        index = self.indexAt(ev.position().toPoint()) if self.simple else QModelIndex()
        return index.row() if index.isValid() and sing_rect(QRectF(self.visualRect(index))).contains(ev.position()) else -1

    def mousePressEvent(self, ev) -> None:
        super().mousePressEvent(ev)
        self._pressed = self._button_at(ev) if ev.button() == Qt.LeftButton else -1

    def mouseDoubleClickEvent(self, ev) -> None:
        if self._button_at(ev) < 0:  # sul tasto il primo clic ha già fatto tutto
            super().mouseDoubleClickEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        super().mouseMoveEvent(ev)
        if self.simple:
            self.viewport().setCursor(Qt.PointingHandCursor if self._button_at(ev) >= 0 else Qt.ArrowCursor)

    def mouseReleaseEvent(self, ev) -> None:
        super().mouseReleaseEvent(ev)
        pressed, self._pressed = self._pressed, -1
        if pressed >= 0 and pressed == self._button_at(ev):
            self.sing.emit()

    # ------------------------------------------------------------------ disegno
    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if not self.count():
            t, p = self.theme, QPainter(self.viewport())  # uno solo: due insieme sullo stesso widget fanno chiudere l'app
            p.setPen(QColor(t.ink if self.simple else {"book": t.ink, "post": t.on_cab}.get(t.look, "#ffffff")))
            p.setFont(title_font(20, t))
            p.drawText(self.viewport().rect().adjusted(40, 0, -40, 0), Qt.AlignCenter | Qt.TextWordWrap, self._hint)
