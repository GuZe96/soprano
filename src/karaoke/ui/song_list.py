"""L'elenco dei brani. Nel juke-box ogni etichetta porta due canzoni dello stesso artista, come quelle di carta."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent, QModelIndex, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QRegion
from PySide6.QtWidgets import QAbstractItemView, QApplication, QListView, QListWidget

from karaoke.i18n import tr
from karaoke.library.db import artist_key
from karaoke.ui.delegates import SongDelegate, parse_song
from karaoke.ui.icons import draw_star
from karaoke.ui.looks import sing_rect
from karaoke.ui.theme import DEFAULT, Theme, fitted, get, title_font

MARGIN, GAP, MIN_W, H, BAND = 16, 8, 226, 82, 20  # bordo, distanza, larghezza minima, altezza, riga dell'artista
TAB = 39  # il codice


class SongList(QListWidget):
    """Una riga del modello per brano, sempre: cambia solo come si disegnano."""
    more_of = Signal(str)  # «un'altra di …?»: l'artista
    sing = Signal()  # vista semplice: il tasto sulla riga, che è già quella scelta

    def __init__(self, wordless: Callable[[int], bool] = lambda _sid: False):
        """wordless: il brano (id) è solo audio e non ha un testo da mostrare."""
        super().__init__()
        self.setObjectName("tiles")
        self.wordless = wordless
        self.theme: Theme = get(DEFAULT)
        self._strips: list[list[int]] = []  # righe del modello, una o due per etichetta
        self._at: list[tuple[int, int]] = []  # riga -> (etichetta, metà)
        self._over: tuple[int, int] | None = None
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
    def strips(self) -> bool:
        return self.theme.look == "juke" and not self.simple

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
        self.scheduleDelayedItemsLayout()
        self.updateGeometries()
        self.viewport().update()

    def set_busy(self, on: bool) -> None:
        if on != self.delegate.busy:
            self.delegate.busy = on
            self.viewport().update()

    def arrange(self, artists: list[str]) -> None:
        """Da chiamare dopo aver riempito l'elenco: due brani di fila dello stesso artista stanno sulla stessa etichetta."""
        self._strips, self._at, last = [], [], None
        for row, artist in enumerate(artists):
            who = artist_key(artist)
            if who and who == last and len(self._strips[-1]) == 1:
                self._strips[-1].append(row)
            else:
                self._strips.append([row])
            last = who
            self._at.append((len(self._strips) - 1, len(self._strips[-1]) - 1))
        self.updateGeometries()

    def hint(self) -> str:
        return self._hint

    def set_hint(self, text: str) -> None:
        self._hint = text
        self.viewport().update()

    # ------------------------------------------------------------------ dove sta ogni etichetta
    def _columns(self) -> tuple[int, int]:
        room = self.viewport().width() - 2 * MARGIN + GAP
        n = max(1, room // (MIN_W + GAP))
        return n, room // n - GAP

    def _rect(self, strip: int, half: int | None = None) -> QRect:
        n, w = self._columns()
        r = QRect(MARGIN + strip % n * (w + GAP), GAP + strip // n * (H + GAP) - self.verticalScrollBar().value(), w, H)
        return r if half is None else QRect(r.left(), r.top() + half * H // 2, w, H // 2)

    def _hit(self, pos: QPoint) -> tuple[int, int] | None:
        n, w = self._columns()
        x, y = pos.x() - MARGIN, pos.y() - GAP + self.verticalScrollBar().value()
        strip = y // (H + GAP) * n + x // (w + GAP)
        if x < 0 or y < 0 or x // (w + GAP) >= n or x % (w + GAP) >= w or y % (H + GAP) >= H or strip >= len(self._strips):
            return None
        return strip, int(y % (H + GAP) >= H // 2)

    def visualRect(self, index: QModelIndex) -> QRect:
        if not self.strips or not 0 <= index.row() < len(self._at):
            return super().visualRect(index)
        return self._rect(*self._at[index.row()])

    def indexAt(self, pos: QPoint) -> QModelIndex:
        if not self.strips:
            return super().indexAt(pos)
        hit = self._hit(pos)
        rows = self._strips[hit[0]] if hit else []
        return self.model().index(rows[hit[1]], 0) if hit and hit[1] < len(rows) else QModelIndex()

    def updateGeometries(self) -> None:
        if not self.strips:
            super().updateGeometries()
            return
        bar, page = self.verticalScrollBar(), self.viewport().height()
        bar.setRange(0, max(-(-len(self._strips) // self._columns()[0]) * (H + GAP) + GAP - page, 0))
        bar.setPageStep(page)
        bar.setSingleStep((H + GAP) // 2)

    def verticalOffset(self) -> int:
        return self.verticalScrollBar().value() if self.strips else super().verticalOffset()

    def scrollTo(self, index: QModelIndex, hint=QAbstractItemView.EnsureVisible) -> None:
        if not self.strips:
            super().scrollTo(index, hint)
        elif 0 <= index.row() < len(self._at):
            r, bar = self._rect(self._at[index.row()][0]), self.verticalScrollBar()
            if r.top() < GAP or hint == QAbstractItemView.PositionAtTop:
                bar.setValue(bar.value() + r.top() - GAP)
            elif r.bottom() > self.viewport().height() - GAP:
                bar.setValue(bar.value() + r.bottom() - self.viewport().height() + GAP)

    def setSelection(self, rect: QRect, command) -> None:
        if not self.strips:
            super().setSelection(rect, command)
        elif (index := self.indexAt(rect.center())).isValid():
            self.selectionModel().select(index, command)

    def visualRegionForSelection(self, selection) -> QRegion:
        if not self.strips:
            return super().visualRegionForSelection(selection)
        out = QRegion()
        for index in selection.indexes():
            out += self.visualRect(index)
        return out

    def moveCursor(self, action, modifiers) -> QModelIndex:
        row = self.currentIndex().row()
        if not self.strips or not self._at:
            return super().moveCursor(action, modifiers)
        A = QAbstractItemView
        if row < 0:
            return self.model().index(0, 0)
        (strip, half), (n, _w) = self._at[row], self._columns()
        page = max(self.viewport().height() // (H + GAP), 1) * n
        last = len(self._strips) - 1
        if action == A.MoveDown:
            strip, half = (strip, 1) if half == 0 and len(self._strips[strip]) > 1 else (strip + n, 0)
        elif action == A.MoveUp:
            strip, half = (strip, 0) if half else (strip - n, 1)
        elif action in (A.MoveLeft, A.MovePrevious, A.MoveRight, A.MoveNext):
            strip += 1 if action in (A.MoveRight, A.MoveNext) else -1
        elif action in (A.MovePageDown, A.MovePageUp):
            strip = min(max(strip + (page if action == A.MovePageDown else -page), 0), last)
        elif action in (A.MoveHome, A.MoveEnd):
            strip = 0 if action == A.MoveHome else last
        if not 0 <= strip <= last:  # oltre il bordo si resta dove si è
            return self.currentIndex()
        rows = self._strips[strip]
        return self.model().index(rows[min(half, len(rows) - 1)], 0)

    # ------------------------------------------------------------------ mouse
    def _missing(self, pos: QPoint) -> str:
        """L'artista della metà vuota sotto il mouse."""
        hit = self._hit(pos) if self.strips else None
        if hit and hit[1] and len(self._strips[hit[0]]) == 1:
            return parse_song(self.model().index(self._strips[hit[0]][0], 0))[1]
        return ""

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
        if self.strips:
            over = self._hit(ev.position().toPoint())
            if over != self._over:
                self._over = over
                self.viewport().setCursor(Qt.PointingHandCursor if self._missing(ev.position().toPoint()) else Qt.ArrowCursor)
                self.viewport().update()

    def leaveEvent(self, ev) -> None:
        super().leaveEvent(ev)
        self._over = None
        self.viewport().update()

    def mouseReleaseEvent(self, ev) -> None:
        super().mouseReleaseEvent(ev)
        pressed, self._pressed = self._pressed, -1
        if pressed >= 0 and pressed == self._button_at(ev):
            self.sing.emit()
        if ev.button() == Qt.LeftButton and (artist := self._missing(ev.position().toPoint())):
            self.more_of.emit(artist)

    # ------------------------------------------------------------------ disegno
    def paintEvent(self, ev) -> None:
        if not self.strips:
            super().paintEvent(ev)
        t, p = self.theme, QPainter(self.viewport())  # uno solo: due insieme sullo stesso widget fanno chiudere l'app
        if not self.count():
            p.setPen(QColor(t.ink if self.simple else {"book": t.ink, "post": t.on_cab}.get(t.look, "#ffffff")))
            p.setFont(title_font(20, t))
            p.drawText(self.viewport().rect().adjusted(40, 0, -40, 0), Qt.AlignCenter | Qt.TextWordWrap, self._hint)
        if not self.strips:
            return
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        n = self._columns()[0]
        top = self.verticalScrollBar().value() // (H + GAP) * n
        for i in range(top, min(top + (self.viewport().height() // (H + GAP) + 2) * n, len(self._strips))):
            self._paint_strip(p, i)

    def _paint_strip(self, p: QPainter, i: int) -> None:
        t, r, rows = self.theme, QRectF(self._rect(i)), self._strips[i]
        body = r.adjusted(TAB, 0, 0, 0)
        half = (H - BAND) / 2
        p.fillRect(r, QColor(t.ink))
        p.fillRect(body, QColor(t.paper))
        artist = ""
        for k in (0, 1):
            area = QRectF(body.left(), body.top() + k * (half + BAND), body.width(), half)
            tab = QRectF(r.left(), r.top() + k * H / 2, TAB, H / 2)
            if k < len(rows):
                index = self.model().index(rows[k], 0)
                fav, artist, title, _kind, code = parse_song(index)
                if self.selectionModel().isSelected(index):
                    p.fillRect(area, QColor(t.side))
                    p.fillRect(tab, QColor(t.side))
                    p.setPen(QColor(t.on_side))
                else:
                    if self._over == (i, k):
                        p.fillRect(area, QColor("#ffffff"))
                    p.setPen(QColor(t.on_cab))
                p.setFont(fitted(code, 17, TAB - 6, t))
                p.drawText(tab, Qt.AlignCenter, code)
                left = right = 9.0
                p.setPen(QColor(t.accent))
                if self.wordless(index.data(Qt.UserRole)):
                    note = tr("senza parole")
                    p.setFont(fitted(note, 12, 70, t, "text"))
                    p.drawText(area.adjusted(0, 0, -8, 0), Qt.AlignRight | Qt.AlignVCenter, note)
                    right += p.fontMetrics().horizontalAdvance(note) + 8
                if fav:
                    draw_star(p, area.left() + 17, area.center().y(), 8, QColor(t.accent))
                    left += 18
                p.setPen(QColor(t.ink))
                room = area.adjusted(left, 0, -right, 0)
                if left != right and QRectF(room).width() > 0 and fitted(title, 15, room.width(), t).pixelSize() >= 15 \
                        and self._width(p, title, room.width()) + 2 * max(left, right) < area.width():
                    room = area  # al centro dell'etichetta, se non tocca la stella o la nota
                p.setFont(fitted(title, 15, room.width(), t, low=11))
                p.drawText(room, Qt.AlignCenter, p.fontMetrics().elidedText(title, Qt.ElideRight, int(room.width())))
            elif artist:
                text = tr("un'altra di {}?", artist)
                p.setPen(QColor(t.accent if self._over == (i, k) else t.muted))
                p.setFont(fitted(text, 14, area.width() - 16, t, "text", low=11))
                p.drawText(area.adjusted(8, 0, -8, 0), Qt.AlignCenter,
                           p.fontMetrics().elidedText(text, Qt.ElideRight, int(area.width() - 16)))
        p.fillRect(QRectF(r.left(), r.top() + H / 2 - 0.5, TAB, 1), QColor("#55504a"))
        band = QRectF(body.left(), body.top() + half, body.width(), BAND)
        p.fillRect(band, QColor(t.paper))
        for y in (band.top(), band.bottom() - 2):
            p.fillRect(QRectF(band.left(), y, band.width(), 2), QColor(t.accent))
        p.setPen(QColor(t.ink))
        p.setFont(fitted(artist, 14, band.width() - 16, t, "text", low=11))
        p.drawText(band.adjusted(8, 0, -8, 0), Qt.AlignCenter, p.fontMetrics().elidedText(artist, Qt.ElideRight, int(band.width() - 16)))

    def _width(self, p: QPainter, title: str, room: float) -> float:
        p.setFont(fitted(title, 15, room, self.theme))
        return p.fontMetrics().horizontalAdvance(title)
