"""Scelta della copertina: proposte da iTunes e Deezer, oppure un'immagine da file."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

from karaoke.i18n import tr
from karaoke.library import covers
from karaoke.ui.task import Task


class CoverDialog(QDialog):
    def __init__(self, query: str, parent=None, search_fn=None, download_fn=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Cambia copertina"))
        self.resize(720, 560)
        self._search_fn = search_fn or covers.candidates
        self._download_fn = download_fn or covers.download
        self._seq = 0  # le risposte di ricerche superate si ignorano
        self._tasks: list[Task] = []
        self.data: bytes | None = None  # immagine scelta; b"" = togli la copertina
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.query = QLineEdit(query)
        self.go = QPushButton(tr("Cerca"))
        self.go.setAutoDefault(False)
        top.addWidget(self.query, 1)
        top.addWidget(self.go)
        v.addLayout(top)
        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setMovement(QListView.Static)
        self.list.setIconSize(QSize(150, 150))
        self.list.setGridSize(QSize(170, 204))
        self.list.setWordWrap(True)
        v.addWidget(self.list, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = bb.button(QDialogButtonBox.Ok)
        self.ok.setText(tr("Usa questa"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Annulla"))
        self.file_btn = bb.addButton(tr("Da file…"), QDialogButtonBox.ActionRole)
        self.remove_btn = bb.addButton(tr("Togli copertina"), QDialogButtonBox.DestructiveRole)
        bb.accepted.connect(self.use_selected)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.go.clicked.connect(self.run_search)
        self.query.returnPressed.connect(self.run_search)
        self.file_btn.clicked.connect(self.from_file)
        self.remove_btn.clicked.connect(lambda: self._finish(b""))
        self.list.itemActivated.connect(lambda _i: self.use_selected())
        self.run_search()

    def _run(self, fn, done) -> None:
        t = Task(fn)
        self._tasks.append(t)
        t.result.connect(done)
        t.start()

    def run_search(self) -> None:
        self._seq += 1
        seq, query = self._seq, self.query.text()
        self.msg.setText(tr("Cerco…"))

        def done(res, err):
            if seq == self._seq:
                self.fill(res or [], err)
        self._run(lambda: self._search_fn(query), done)

    def fill(self, found: list, err: str = "") -> None:
        self.list.clear()
        for label, thumb, url in found:
            img = QImage.fromData(thumb)
            if img.isNull():
                continue
            it = QListWidgetItem(QIcon(QPixmap.fromImage(img)), label)
            it.setData(Qt.UserRole, url)
            it.setToolTip(label)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.msg.setText(err or ("" if self.list.count() else tr("Niente trovato: prova a cambiare le parole.")))

    def use_selected(self) -> None:
        it = self.list.currentItem()
        if it is None or not self.ok.isEnabled():
            return
        url = it.data(Qt.UserRole)
        self.ok.setEnabled(False)
        self.msg.setText(tr("Scarico la copertina…"))

        def done(data, err):
            self.ok.setEnabled(True)
            if data:
                if self.isVisible():  # annullata nel frattempo: non si salva
                    self._finish(data)
            else:
                self.msg.setText(err or tr("Non sono riuscito a scaricarla."))
        self._run(lambda: self._download_fn(url), done)

    def from_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Copertina"), "", tr("Immagini ({})", "*.jpg *.jpeg *.png *.webp *.bmp"))
        if not path:
            return
        try:
            data = Path(path).read_bytes()
        except OSError:
            data = b""
        if QImage.fromData(data).isNull():
            self.msg.setText(tr("Non riesco a usare questa immagine."))
        else:
            self._finish(data)

    def _finish(self, data: bytes) -> None:
        self.data = data
        self.accept()
