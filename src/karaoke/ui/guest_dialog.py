"""Finestra «Coda da cellulare»: accende/spegne il server e mostra il QR da inquadrare."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from karaoke.i18n import tr
from karaoke.ui.qr_widget import QrWidget
from karaoke.web.guest_server import GuestServer


class GuestDialog(QDialog):
    def __init__(self, server: GuestServer, parent=None):
        super().__init__(parent)
        self.server = server
        self.setWindowTitle(tr("Coda da cellulare"))
        self.resize(420, 560)
        v = QVBoxLayout(self)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.qr = QrWidget("")
        self.url = QLabel("")
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.url.setWordWrap(True)
        self.url.setObjectName("muted")
        self.toggle = QPushButton("")
        self.toggle.setObjectName("primary")
        close = QPushButton(tr("Chiudi"))
        row = QHBoxLayout()
        row.addWidget(self.toggle)
        row.addWidget(close)
        v.addWidget(self.info)
        v.addWidget(self.qr, 1)
        v.addWidget(self.url)
        v.addLayout(row)
        self.toggle.clicked.connect(self.flip)
        close.clicked.connect(self.accept)
        self.refresh()

    def flip(self) -> None:
        if self.server.running:
            self.server.stop()
        else:
            try:
                self.server.start()
            except OSError as e:
                self.info.setText(tr("Non riesco ad accendere il servizio: {}", e))
                return
        self.refresh()

    def refresh(self) -> None:
        if self.server.running:
            u = self.server.url()
            self.info.setText(tr("Gli ospiti inquadrano il QR (stesso Wi-Fi di questo PC), scrivono il nome e scelgono il brano. "
                                 "Se non c'è, possono farlo scaricare a questo PC da YouTube. Non possono cancellare né far partire niente."))
            self.qr.set_text(u)
            self.url.setText(u)
            self.toggle.setText(tr("Spegni"))
        else:
            self.info.setText(tr("Spento. Quando lo accendi, gli ospiti sul tuo Wi-Fi potranno mettere brani in coda dal telefono. Windows può chiedere di consentire la rete: scegli «reti private»."))
            self.qr.set_text("")
            self.url.setText("")
            self.toggle.setText(tr("Accendi"))
