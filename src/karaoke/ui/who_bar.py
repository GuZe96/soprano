"""La striscia sotto i brani: «Azzurro, chi la canta?» con i nomi della serata. Un clic e la canzone è in coda."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from karaoke.i18n import tr

NAME_LIMIT = 30


class WhoBar(QWidget):
    """Tre stati: un brano scelto (i nomi), una ricerca (cercala su YouTube), niente (un aiuto). L'altezza non cambia:
    se l'elenco si muovesse fra i due clic, il doppio clic metterebbe in coda un altro brano."""
    named = Signal(str)
    online = Signal()

    def __init__(self, hint: QLabel, parent=None):
        super().__init__(parent)
        self.setObjectName("who")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(64)
        self.song = self.text = ""
        self._names: list[str] = []
        h = QHBoxLayout(self)
        h.setContentsMargins(24, 8, 18, 8)
        h.setSpacing(6)
        self.hint = hint
        self.label = QLabel()
        h.addWidget(self.label)
        h.addWidget(hint, 1)
        self._holder = QHBoxLayout()
        self._holder.setSpacing(6)
        h.addLayout(self._holder)
        self._buttons: list[QPushButton] = []
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(NAME_LIMIT)
        self.name_edit.setPlaceholderText(tr("Nome di chi canta, poi Invio"))
        self.name_edit.setAccessibleName(tr("Nome di chi canta"))
        self.name_edit.installEventFilter(self)
        self.plus_btn = QPushButton("+")
        self.plus_btn.setObjectName("dark")
        self.plus_btn.setAccessibleName(tr("Un altro nome"))
        self.plus_btn.setToolTip(tr("Un altro nome"))
        self.plus_btn.setFixedWidth(46)
        self.online_btn = QPushButton()
        for w in (self.name_edit, self.plus_btn, self.online_btn):
            h.addWidget(w)
        h.addStretch(0)
        self.name_edit.returnPressed.connect(self._typed)
        self.plus_btn.clicked.connect(self._ask_name)
        self.online_btn.clicked.connect(self.online)
        self._typing = False
        self.refresh()

    def set_song(self, title: str) -> None:
        if title != self.song:
            self.song, self._typing = title, False
            self.name_edit.clear()
            self.refresh()

    def set_text(self, text: str) -> None:
        if text != self.text:
            self.text = text
            self.refresh()

    def set_names(self, names: list[str]) -> None:
        if names != self._names:
            self._names = list(names)
            for b in self._buttons:
                self._holder.removeWidget(b)
                b.deleteLater()
            self._buttons = []
            for name in names:
                b = QPushButton(name.replace("&", "&&"))
                b.clicked.connect(lambda _c=False, n=name: self.named.emit(n))
                self._holder.addWidget(b)
                self._buttons.append(b)
            self.refresh()

    def refresh(self) -> None:
        on, search = bool(self.song), bool(self.text) and not self.song
        self.hint.setVisible(not on and not search)
        self.label.setVisible(on or search)
        self.label.setText(tr("{}, chi la canta?", self.song) if on else tr("Non c'è?"))
        self.online_btn.setVisible(search)
        self.online_btn.setText(tr("Cerca «{}» su YouTube", self.text[:40]).replace("&", "&&"))
        typing = on and (self._typing or not self._names)
        self.name_edit.setVisible(typing)
        self.plus_btn.setVisible(on and not typing)
        if self.property("on") != ("true" if on else "false"):
            self.setProperty("on", "true" if on else "false")
            for w in (self, self.label, self.hint):
                w.style().unpolish(w)
                w.style().polish(w)
        self._fit(on and not typing)

    def _fit(self, show: bool) -> None:
        """Quanti nomi ci stanno: gli ultimi che hanno cantato sono i primi. Un titolo lungo si taglia."""
        full = self.label.text()
        self.label.setMinimumWidth(0)
        self.label.setMaximumWidth(max(self.width() * 2 // 5, 120))
        self.label.setToolTip(full)
        room = self.width() - 24 - 18 - 46 - 12 - min(self.label.sizeHint().width(), self.label.maximumWidth())
        for b in self._buttons:
            room -= b.sizeHint().width() + 6
            b.setVisible(show and room >= 0)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._fit(bool(self.song) and self.name_edit.isHidden())

    def _ask_name(self) -> None:
        self._typing = True
        self.refresh()
        self.name_edit.setFocus()

    def _typed(self) -> None:
        if name := self.name_edit.text().strip():
            self.name_edit.clear()
            self._typing = False
            self.named.emit(name)

    def eventFilter(self, obj, ev) -> bool:
        if obj is self.name_edit and ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
            self._typing = False
            self.name_edit.clear()
            self.refresh()
            return True
        return super().eventFilter(obj, ev)
