"""Il pannello di destra: chi ha il microfono e chi lo aspetta. Nel juke-box la coda è il filo del microfono."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

from karaoke.i18n import tr
from karaoke.ui.branding import draw_cable
from karaoke.ui.delegates import WIRE, WIRE_X, QueueDelegate
from karaoke.ui.now_card import MIC_TAIL, NowCard
from karaoke.ui.theme import DEFAULT, Theme, get


class QueuePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("side")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.theme: Theme = get(DEFAULT)
        self.simple = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 18)
        v.setSpacing(8)
        self.now_card = NowCard()
        v.addWidget(self.now_card)
        self.pass_btn = QPushButton()
        self.pass_btn.setToolTip(tr("Ferma la canzone e chiama il prossimo"))
        self.head = QLabel()
        self.head.setObjectName("heading")
        self.list = QListWidget()
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setMouseTracking(True)
        self.list.setAccessibleName(tr("In coda"))
        self.delegate = QueueDelegate(self)
        self.list.setItemDelegate(self.delegate)
        self.phone_btn = QPushButton()
        self.phone_btn.setObjectName("dark")
        self.phone_btn.setToolTip(tr("Gli ospiti scelgono i brani dal telefono (QR)"))
        self._rows = []
        for w, stretch in ((self.pass_btn, 0), (self.head, 0), (self.list, 1), (self.phone_btn, 0)):
            row = QHBoxLayout()
            row.addWidget(w)
            v.addLayout(row, stretch)
            self._rows.append(row)
        # tasti sulla riga scelta: sono figli dell'elenco, così stanno sempre sopra di lei
        self.tools = QWidget(self.list.viewport())
        self.tools.setObjectName("tools")
        h = QHBoxLayout(self.tools)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.tone_down, self.tone_up, self.rm_btn = QPushButton("\u2212"), QPushButton("+"), QPushButton(tr("Togli"))
        for b, name in ((self.tone_down, tr("Abbassa il tono")), (self.tone_up, tr("Alza il tono")), (self.rm_btn, tr("Togli dalla coda"))):
            b.setToolTip(name)
            b.setAccessibleName(name)
            h.addWidget(b)
        self.tools.hide()
        self.list.itemSelectionChanged.connect(self.place_tools)
        self.list.verticalScrollBar().valueChanged.connect(lambda _v: self.place_tools())
        self.list.viewport().installEventFilter(self)

    def set_theme(self, t: Theme) -> None:
        self.theme = self.delegate.theme = t
        self.delegate.simple = self.now_card.simple = self.simple
        self.setFixedWidth(360 if self.simple else 400)
        self.now_card.set_theme(t)
        self.pass_btn.setText(tr("Prossima canzone") if self.simple else tr("Passa il microfono"))
        self.phone_btn.setText(tr("Scegli dal telefono") if self.simple else tr("Mostra il QR in TV"))
        for b in (self.tone_down, self.tone_up):
            b.setVisible(not self.simple)
        juke = self.wired
        self.head.setVisible(not juke)
        self.refresh()
        for row, w in zip(self._rows, (self.pass_btn, self.head, self.list, self.phone_btn)):
            row.setContentsMargins(0 if juke and w is self.list else 76 if juke else 22, 0, 0 if w is self.list and juke else 22, 0)
        self.list.scheduleDelayedItemsLayout()
        self.update()

    @property
    def wired(self) -> bool:
        """La coda è appesa al filo del microfono."""
        return self.theme.look == "juke" and not self.simple

    def refresh(self) -> None:
        """La coda è cambiata."""
        after, n = tr(self.theme.after), self.list.count()
        if self.simple:
            after = tr("In coda {}", n) if n else tr("Nessuna canzone in coda")
        self.head.setText(after.upper() if self.theme.look == "tele" else after)
        self.place_tools()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self.now_card.set_small(self.height() < 640)

    def place_tools(self) -> None:
        it = self.list.currentItem()
        show = it is not None and it.isSelected()
        if show:
            self.tools.layout().invalidate()  # con un'altra grafica o lingua i tasti hanno un'altra larghezza
            r, size = self.list.visualItemRect(it), self.tools.sizeHint()
            self.list.itemDelegate().tools = size.width() + 16
            self.tools.setGeometry(r.right() - size.width() - 10, r.center().y() - size.height() // 2, size.width(), size.height())
        self.tools.setVisible(show)

    def eventFilter(self, _obj, ev) -> bool:
        if ev.type() == QEvent.Resize:
            self.place_tools()
        return False

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if not self.wired:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x, y = (v * self.now_card.scale for v in MIC_TAIL)
        wire = QPainterPath(QPointF(x + 2, y))
        wire.cubicTo(56, y + 10, 24, y - 2, 26, y + 36)
        wire.cubicTo(28, y + 66, WIRE_X, y + 58, WIRE_X, y + 88)
        wire.lineTo(WIRE_X, self.height() + WIRE)
        draw_cable(p, wire, self.theme.on_cab, WIRE)
