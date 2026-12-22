"""Volumi e muto a portata di mano, nella barra in basso. La musica è lo stesso cursore del mixer, i microfoni sono il
volume generale: uno per uno si regolano nel mixer."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QSizePolicy, QSlider, QWidget

from karaoke.i18n import tr
from karaoke.ui.icons import icon

MUTED_RED, MUTED_RED_DARK = "#b3121a", "#ff7a70"  # il secondo sui fondi scuri


class VolumeControls(QWidget):
    def __init__(self, music: QSlider, mic_volume: int, muted: bool, parent=None):
        """music: il cursore del mixer, da tenere allineato in entrambi i sensi."""
        super().__init__(parent)
        self.setObjectName("plain")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)  # mai schiacciato: muto e cursori si sovrappongono
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(0)
        self.base, self.mic = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        for col, (text, name, slider, value) in enumerate(((tr("Musica"), tr("Volume musica"), self.base, music.value()),
                                                           (tr("Microfoni"), tr("Volume microfoni"), self.mic, mic_volume))):
            label = QLabel(text)
            slider.setRange(0, 100)
            slider.setValue(value)
            slider.setFixedWidth(100)
            slider.setAccessibleName(name)
            grid.addWidget(label, 0, col)
            grid.addWidget(slider, 1, col)
        self.base.valueChanged.connect(music.setValue)
        music.valueChanged.connect(self.base.setValue)
        self.mute = QPushButton()  # solo l'icona: microfono; rosso e barrato = muto
        self.mute.setCheckable(True)
        self.mute.setToolTip(tr("Muto microfoni"))
        self.mute.setAccessibleName(tr("Muto microfoni"))
        self.mute.setIconSize(QSize(28, 28))
        self.mute.setStyleSheet("QPushButton, QPushButton:checked { border: none; background: transparent; padding: 4px; }"
                                "QPushButton:focus { background: rgba(127, 127, 127, 90); }")
        self._color = "#ffffff"
        self.mute.toggled.connect(self._draw_mute)
        self.mute.setChecked(muted)
        grid.addWidget(self.mute, 0, 2, 2, 1)
        self._draw_mute()
        self.simple = False
        self.mute.toggled.connect(self._show_mute)

    def set_simple(self, on: bool) -> None:
        self.simple = on
        self._show_mute()

    def _show_mute(self, *_) -> None:
        """Nella vista semplice il muto si vede solo se è acceso: altrimenti nessuno capirebbe perché il microfono tace."""
        self.mute.setVisible(not self.simple or self.mute.isChecked())

    def set_icon_color(self, color: str) -> None:
        self._color = color
        self._draw_mute()

    def _draw_mute(self, *_) -> None:
        off = self.mute.isChecked()
        red = MUTED_RED if QColor(self._color).lightness() < 128 else MUTED_RED_DARK
        self.mute.setIcon(icon("mic_off" if off else "mic", red if off else self._color))

    def set_mic_enabled(self, on: bool) -> None:
        self.mic.setEnabled(on)
        self.mute.setEnabled(on)
