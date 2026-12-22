"""Il mixer: un canale per microfono con il nome di chi canta, la musica, l'eco. Al posto delle impostazioni audio."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDial, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                               QSlider, QSpinBox, QVBoxLayout, QWidget)

from karaoke.i18n import tr
from karaoke.ui.theme import DEFAULT, Theme, fitted, get

CAP, SEGMENTS = 34, 18  # altezza del cursore, tacche luminose
METAL, DARK, TICK = "#e9e6da", "#3a3836", "#8d887f"

ECHO = ("spento", "poco", "medio", "tanto")  # da 0 al massimo
NOISE = ("lasciati", "tagliati poco", "tagliati", "tagliati molto")


class Fader(QSlider):
    """Cursore verticale da mixer, con accanto le tacche del volume che arriva. Si va dove si clicca."""

    def __init__(self, value: int, name: str, meter: bool = True):
        super().__init__(Qt.Vertical)
        self.setRange(0, 100)
        self.setValue(value)
        self.setAccessibleName(name)
        self.setMinimumSize(118, 220)
        self.meter, self.level = meter, 0.0
        self.cap, self.lamp, self.hot = "#ffffff", "#8fd8ea", "#d4262c"

    def set_level(self, level: float) -> None:
        level = min(max(level, 0.0), 1.0)
        if int(level * SEGMENTS) != int(self.level * SEGMENTS):
            self.update()
        self.level = level

    def _at(self, ev) -> int:
        return round(100 * (1 - (ev.position().y() - CAP / 2) / max(self.height() - CAP, 1)))

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self.setValue(self._at(ev))

    def mouseMoveEvent(self, ev) -> None:
        if self.isSliderDown():
            self.setValue(self._at(ev))

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.setSliderDown(False)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1d1b1a"))
        h, x = self.height() - CAP, self.width() * (0.36 if self.meter else 0.5)
        y0 = CAP / 2
        p.fillRect(QRectF(x - 3, y0, 6, h), QColor("#000000"))
        for i in range(11):
            p.fillRect(QRectF(x - 32, y0 + i * h / 10 - 1, 14 if i % 5 == 0 else 8, 2), QColor("#6d6963"))
        if self.meter:
            step = h / SEGMENTS
            for i in range(SEGMENTS):
                lit = self.isEnabled() and i < self.level * SEGMENTS
                p.fillRect(QRectF(self.width() * 0.74, y0 + h - (i + 1) * step + 2, 18, step - 4),
                           QColor((self.hot if i > 15 else self.lamp) if lit else DARK))
        if not self.isEnabled():
            return
        y = y0 + h * (1 - self.value() / 100)
        cap = QRectF(x - 25, y - CAP / 2, 50, CAP)
        p.fillRect(cap, QColor(self.cap))
        p.fillRect(QRectF(cap.left(), y - 2, 50, 4), QColor(self.cap).darker(180))
        if self.hasFocus():
            p.setPen(QColor(self.lamp))
            p.drawRect(cap.adjusted(-3, -3, 3, 3))


class Knob(QDial):
    def __init__(self, value: int, name: str):
        super().__init__()
        self.setRange(0, 100)
        self.setValue(value)
        self.setAccessibleName(name)
        self.setFixedSize(76, 76)
        self.lamp = "#8fd8ea"

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(38, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.lamp if self.hasFocus() else TICK))
        for i in range(11):
            a = math.radians(-135 + 27 * i)
            p.drawEllipse(QPointF(36 * math.sin(a), -36 * math.cos(a)), 1.6, 1.6)
        p.setBrush(QColor(DARK))
        p.drawEllipse(QPointF(0, 0), 33, 33)
        p.setBrush(QColor(METAL if self.isEnabled() else TICK))
        p.drawEllipse(QPointF(0, 0), 26, 26)
        p.rotate(-135 + 270 * self.value() / 100)
        p.setBrush(QColor("#141414"))
        p.drawRect(QRectF(-2.5, -26, 5, 17))


class Tape(QLabel):
    """Il nastro di carta sopra il canale, con il nome scritto."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(40)
        self.theme: Theme = get(DEFAULT)
        self.on = True

    def show_name(self, name: str, on: bool = True) -> None:
        if (name, on) != (self.text(), self.on):
            self.setText(name)
            self.on = on
            self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(METAL if self.on else "#2b2927"))
        p.setPen(QColor("#141414" if self.on else "#c9c5bd"))
        p.setFont(fitted(self.text(), 20, self.width() - 12, self.theme, low=11))
        p.drawText(self.rect(), Qt.AlignCenter, p.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width() - 12))


def _column(width: int = 150) -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    w.setObjectName("plain")
    w.setFixedWidth(width)
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(10)
    return w, v


class Mixer(QDialog):
    listen = Signal(int)  # «Parlaci dentro» sul canale n

    def __init__(self, settings, names, parent=None):
        """names: i nomi dei canali quando non canta nessuno."""
        super().__init__(parent)
        s = settings
        self.setObjectName("mixer")
        self.setWindowTitle(tr("Mixer"))
        self.names = names
        self.singer, self.levels = "", None  # levels(): volume di ogni microfono scelto, in ordine
        self.tapes, self.vols, self.mutes, self.inputs, self.ears = [], [], [], [], []
        row = QHBoxLayout()
        row.setSpacing(16)
        for i, (name, m) in enumerate(zip(names, (s.mics or []) + [{}] * len(names))):
            w, v = _column()
            tape, vol = Tape(), Fader(m.get("volume", 100), tr(name))
            mute, box, ear = QPushButton(), QComboBox(), QPushButton(tr("Parlaci dentro"))
            mute.setCheckable(True)
            mute.setChecked(m.get("muted", False))
            box.setAccessibleName(tr("Ingresso: {}", tr(name)))
            ear.setToolTip(tr("Ascolta tutti gli ingressi per qualche secondo e sceglie quello in cui stai parlando"))
            ear.clicked.connect(lambda _c=False, n=i: self.listen.emit(n))
            for x in (tape, vol, mute, ear, box):
                v.addWidget(x, 1 if x is vol else 0)
            v.setAlignment(vol, Qt.AlignHCenter)
            for keep, x in ((self.tapes, tape), (self.vols, vol), (self.mutes, mute), (self.inputs, box), (self.ears, ear)):
                keep.append(x)
            mute.toggled.connect(lambda *_: self.refresh())
            box.currentIndexChanged.connect(lambda *_: self.refresh())
            row.addWidget(w)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedWidth(2)
        row.addWidget(rule)
        w, v = _column()
        self.music_tape, self.music, self.music_out = Tape(), Fader(s.base_volume, tr("Volume musica"), meter=False), QComboBox()
        self.music_tape.show_name(tr("Musica"))
        self.music_out.setAccessibleName(tr("Uscita musica"))
        v.addWidget(self.music_tape)
        v.addWidget(self.music, 1, Qt.AlignHCenter)
        v.addWidget(self.music_out)
        row.addWidget(w)

        side = QGridLayout()
        side.setHorizontalSpacing(10)
        self.reverb, self.gate = Knob(s.reverb, tr("Eco")), Knob(s.mic_gate, tr("Rumori"))
        self._knobs = []
        for i, (knob, name, words) in enumerate(((self.reverb, tr("Eco"), ECHO), (self.gate, tr("Rumori"), NOISE))):
            title, note = QLabel(name), QLabel()
            title.setObjectName("heading")
            note.setObjectName("muted")
            side.addWidget(knob, 2 * i, 0, 2, 1)
            side.addWidget(title, 2 * i, 1, Qt.AlignBottom)
            side.addWidget(note, 2 * i + 1, 1, Qt.AlignTop)
            self._knobs.append((knob, note, words))
            knob.valueChanged.connect(lambda *_: self.refresh())
        self.feedback = QCheckBox(tr("Ferma i fischi dalle casse"))
        self.feedback.setChecked(s.mic_feedback)
        self.test_btn = QPushButton(tr("Prova le casse"))
        self.test_btn.setToolTip(tr("Suona una nota breve nell'uscita dei microfoni"))
        side.addWidget(self.feedback, 4, 0, 1, 2)
        side.addWidget(self.test_btn, 5, 0, 1, 2)
        side.setRowStretch(6, 1)
        row.addLayout(side)

        foot = QGridLayout()
        foot.setHorizontalSpacing(12)
        self.mode = QComboBox()
        self.mode.addItem(tr("Microfono USB nel PC"), "usb")
        self.mode.addItem(tr("Mixer (al PC va solo la musica)"), "mixer")
        self.mode.setCurrentIndex(0 if s.mic_mode == "usb" else 1)
        self.mic_out = QComboBox()
        self.pitch, self.speed, self.delay = QSpinBox(), QSpinBox(), QSpinBox()
        self.pitch.setRange(-12, 12)
        self.pitch.setSuffix(tr(" semitoni"))
        self.speed.setRange(50, 150)
        self.speed.setSingleStep(5)
        self.speed.setSuffix(" %")
        self.speed.setValue(100)
        self.delay.setRange(-2000, 2000)
        self.delay.setSingleStep(50)
        self.delay.setSuffix(" ms")
        self.delay.setValue(s.lyrics_delay_ms)
        self.delay.setToolTip(tr("Vale per tutte le canzoni: serve se la TV mostra l'immagine in ritardo (+ = testo più tardi)"))
        for i, (name, x) in enumerate(((tr("Modo"), self.mode), (tr("Uscita microfoni"), self.mic_out),
                                       (tr("Tono della canzone"), self.pitch), (tr("Velocità"), self.speed),
                                       (tr("Ritardo del testo"), self.delay))):
            label = QLabel(name)
            label.setObjectName("muted")
            label.setBuddy(x)
            foot.addWidget(label, 0, i)
            foot.addWidget(x, 1, i)
            foot.setColumnStretch(i, 2 if i < 2 else 1)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(18)
        v.addLayout(row, 1)
        v.addLayout(foot)
        self.note = QLabel()  # microfoni accesi, o perché non lo sono
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        for box in (*self.inputs, self.music_out, self.mic_out):  # un nome lungo non allarga il canale
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(8)
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._move)
        self.refresh()

    def set_theme(self, t: Theme) -> None:
        for tape in (*self.tapes, self.music_tape):
            tape.theme = t
            tape.update()
        lamp = t.side if t.look == "juke" else t.accent
        for f in (*self.vols, self.music, self.reverb, self.gate):
            f.lamp = lamp
            f.update()
        self.music.cap = "#d4262c" if t.look == "juke" else t.accent

    def set_singer(self, singer: str) -> None:
        if singer != self.singer:
            self.singer = singer
            self.refresh()

    def refresh(self) -> None:
        """Nomi sui nastri, tasti e scritte delle manopole."""
        singer = self.singer
        for name, tape, vol, mute, box, ear in zip(self.names, self.tapes, self.vols, self.mutes, self.inputs, self.ears):
            on = bool(box.currentData())
            tape.show_name(singer if on and singer and not mute.isChecked() else tr(name) if on else tr("libero"), on)
            if on and not mute.isChecked():
                singer = ""  # chi canta ha il primo microfono acceso
            vol.setEnabled(on and box.isEnabled())
            mute.setVisible(on)
            mute.setText(tr("Riaccendi") if mute.isChecked() else tr("Muto"))
            ear.setVisible(not on)
        for knob, note, words in self._knobs:
            v = knob.value()
            note.setText(tr(words[0] if v == 0 else words[1] if v < 40 else words[2] if v < 70 else words[3]))

    def set_mics_enabled(self, on: bool) -> None:
        for w in (*self.mutes, *self.inputs, *self.ears, self.reverb, self.gate, self.feedback, self.mic_out, self.test_btn):
            w.setEnabled(on)
        self.refresh()

    def _move(self) -> None:
        levels = iter(self.levels() if self.levels else ())
        for vol, box in zip(self.vols, self.inputs):
            vol.set_level(next(levels, 0.0) if box.currentData() else 0.0)

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._timer.start()

    def hideEvent(self, ev) -> None:
        super().hideEvent(ev)
        self._timer.stop()
