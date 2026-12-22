"""Brani (tranne le etichette del juke-box: song_list.py) e coda, disegnati a mano."""
from __future__ import annotations

import os
import re
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from karaoke.i18n import tr
from karaoke.library.db import song_code
from karaoke.ui.branding import curls, draw_cable
from karaoke.ui.looks import QUEUES, ROWS, Row, initial, line
from karaoke.ui.theme import DEFAULT, Theme, fitted, get, singer_font, text_font, title_font

_SONG = re.compile(r"^(★ )?(.*?)\s+\[([^\]]*)\]$")
_QUEUE = re.compile(r"^(\d+)\. (.*?): (.*?)\s+\(tonalità ([+-]?\d+)\)$")
COVER_ROLE = Qt.UserRole + 1  # percorso di cover.jpg
CODE_ROLE = Qt.UserRole + 2  # numero dell'etichetta (Song.code)
WIRE_X, WIRE = 40, 8  # il filo del microfono nel pannello della coda: dove passa e quanto è spesso
ART = 150  # lato in pixel: nelle cassette è di 43, il doppio e più sugli schermi ingranditi


@lru_cache(maxsize=300)  # circa 25 MB: più di quante ne stanno su uno schermo grande
def _art(path: str, _changed: int) -> QPixmap:
    r = QImageReader(path)
    size = r.size()
    if min(size.width(), size.height()) > ART:
        r.setScaledSize(size.scaled(ART, ART, Qt.KeepAspectRatioByExpanding))
    return QPixmap.fromImageReader(r)


def load_art(path: str | None) -> QPixmap | None:
    if not path:
        return None
    try:
        art = _art(path, os.stat(path).st_mtime_ns)
    except OSError:
        return None
    return None if art.isNull() else art


def parse_song(index) -> tuple[bool, str, str, str, str]:
    """(preferito, artista, titolo, tipo, codice)"""
    text = index.data(Qt.DisplayRole) or ""
    m = _SONG.match(text)
    fav, label, kind = (bool(m.group(1)), m.group(2), m.group(3)) if m else (False, text, "")
    artist, _, title = label.partition(" - ")
    if not title:
        artist, title = "", label
    number = index.data(CODE_ROLE)
    return fav, artist, title, kind, song_code(number) if number else ""


class _Base(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get(DEFAULT)
        self.simple = False


class SongDelegate(_Base):
    """Un brano nelle grafiche di looks.py."""
    busy = False  # vista semplice: c'è già una canzone, quindi il tasto mette in coda

    def sizeHint(self, option, index) -> QSize:
        min_w, h = ROWS.get("simple" if self.simple else self.theme.look, (240, 41))[:2]
        w = option.widget.viewport().width() - (0 if self.simple else 16) if option.widget is not None else 250  # Qt tiene posto per la barra
        return QSize(w // max(1, w // min_w) if min_w else w, h)

    def paint(self, p: QPainter, opt, index) -> None:
        t, look = self.theme, "simple" if self.simple else self.theme.look
        if look not in ROWS:
            return
        p.save()
        fav, artist, title, kind, code = parse_song(index)
        n, letter = index.row(), ""
        if self.simple and self.parent().wordless(index.data(Qt.UserRole)):
            artist = f"{artist} · {tr('senza parole')}" if artist else tr("senza parole")
        if look == "book":
            letter = initial(title)
            if n and initial(parse_song(index.siblingAtRow(n - 1))[2]) == letter:
                letter = ""
        ROWS[look][2](p, QRectF(opt.rect), t, Row(
            index.data(CODE_ROLE) or 0, n, fav, artist, title, kind, code, bool(opt.state & QStyle.State_Selected),
            bool(opt.state & QStyle.State_MouseOver), load_art(index.data(COVER_ROLE)) if look == "tape" else None, letter,
            tr("Metti in coda") if self.busy else tr("Canta")))
        p.restore()


class QueueDelegate(_Base):
    H = {"juke": 70, "book": 66}  # le altre 58
    tools = 142  # posto per i tasti sulla riga scelta: lo aggiorna queue_panel.py, le scritte cambiano con la lingua

    def sizeHint(self, option, index) -> QSize:
        return QSize(100, 60 if self.simple else self.H.get(self.theme.look, 58))

    def paint(self, p: QPainter, opt, index) -> None:
        p.save()
        if self.simple:
            self._simple(p, QRectF(opt.rect), bool(opt.state & QStyle.State_Selected), bool(opt.state & QStyle.State_MouseOver),
                         index.data(Qt.DisplayRole) or "")
            p.restore()
            return
        t, q = self.theme, QUEUES[self.theme.look]
        text = index.data(Qt.DisplayRole) or ""
        m = _QUEUE.match(text)
        n, who, label, tone = (m.group(1), m.group(2), m.group(3), int(m.group(4))) if m else ("", "", text, 0)
        artist, _, title = label.partition(" - ")
        if not title:
            artist, title = "", label
        singer = who if who != "—" else ""  # con il nome, il nome in grande; senza, il titolo
        r = QRectF(opt.rect)
        sel = bool(opt.state & QStyle.State_Selected)
        if t.look == "juke":
            self._on_the_wire(p, r, sel, bool(opt.state & QStyle.State_MouseOver), singer or title,
                              (f"{title}, {artist}" if artist else title) if singer else artist, tone)
            p.restore()
            return
        if q.card:
            r = r.adjusted(0, 0, -5, -8)
            p.fillRect(r.translated(4, 4), QColor(t.well))
        back = q.sel if sel else q.hover if opt.state & QStyle.State_MouseOver else q.card
        if back:
            p.fillRect(r, QColor(back))
        if q.rule_h:
            p.fillRect(QRectF(r.left(), r.top(), r.width(), q.rule_h), QColor(q.rule))
        number, name, sub = (QColor(q.sel_ink if sel else c) for c in (q.number, q.name, q.sub))
        p.setPen(number)
        p.setFont(title_font(20, t))
        p.drawText(QRectF(r.left() + (12 if q.card else 4), r.top(), 38, r.height()), Qt.AlignLeft | Qt.AlignVCenter, n)
        x, right = r.left() + 44, r.right() - (self.tools if sel else 8)
        if tone:
            p.setFont(title_font(13, t))
            p.drawText(QRectF(right - 40, r.top(), 40, r.height()), Qt.AlignRight | Qt.AlignVCenter, f"{tone:+d}")
            right -= 46
        p.setPen(name)
        p.setFont(singer_font(17 if t.look in ("tape", "book") else 15, t))
        line(p, QRectF(x, r.top() + 5, right - x, 27), singer or title)
        p.setPen(sub)
        p.setFont(text_font(13, t=t))
        line(p, QRectF(x, r.top() + 30, right - x, 22), label if singer else artist)
        p.restore()

    def _simple(self, p: QPainter, r: QRectF, sel: bool, hover: bool, text: str) -> None:
        """Vista semplice: prima la canzone, sotto chi la canta (se si sa) e l'artista."""
        t, m = self.theme, _QUEUE.match(text)
        n, who, label = m.group(1, 2, 3) if m else ("", "—", text)
        artist, _, title = label.partition(" - ")
        if not title:
            artist, title = "", label
        q, shade = QUEUES[t.look], QColor(t.on_panel)
        for on, alpha, area in ((sel, 45, r), (hover and not sel, 22, r), (True, 70, QRectF(r.left(), r.bottom() - 1, r.width(), 1))):
            if on:
                shade.setAlpha(alpha)
                p.fillRect(area, shade)
        if sel and q.sel:  # i tasti sulla riga scelta hanno i colori fatti per questo fondo
            p.fillRect(r, QColor(q.sel))
        ink = QColor(q.sel_ink if sel and q.sel else t.on_panel)
        p.setPen(ink)
        p.setFont(title_font(17, t))
        p.drawText(QRectF(r.left() + 4, r.top(), 28, r.height()), Qt.AlignLeft | Qt.AlignVCenter, n)
        x, right = r.left() + 34, r.right() - (self.tools if sel else 6)
        p.setFont(fitted(title, 17, right - x, t, low=15))
        line(p, QRectF(x, r.top() + 7, right - x, 25), title)
        p.setFont(text_font(14, t=t))
        line(p, QRectF(x, r.top() + 32, right - x, 20), " · ".join(y for y in (who if who != "—" else "", artist) if y))

    def _on_the_wire(self, p: QPainter, r: QRectF, sel: bool, hover: bool, big: str, small: str, tone: int) -> None:
        """Juke-box: chi aspetta è una spira del filo del microfono (il filo dritto lo disegna il pannello)."""
        t = self.theme
        if sel or hover:
            p.fillRect(QRectF(66, r.top() + 3, r.right() - 66, r.height() - 6), QColor(t.cab).darker(135 if sel else 115))
        loop = QPainterPath(QPointF(WIRE_X, r.center().y() - 8))
        curls(loop, WIRE_X, r.center().y() - 8, 1, 16, 13, down=True)
        p.setRenderHint(QPainter.Antialiasing)
        draw_cable(p, loop, t.on_cab, WIRE)
        p.setPen(QColor(t.on_cab))
        x, right = 76.0, r.right() - (self.tools if sel else 24)
        if tone:
            text = tr("tono {}", f"{tone:+d}".replace("-", "\u2212"))
            p.setFont(text_font(16, True))
            w = p.fontMetrics().horizontalAdvance(text) + 2
            p.drawText(QRectF(right - w, r.top() + 10, w, 28), Qt.AlignRight | Qt.AlignVCenter, text)
            right -= w + 10
        p.setFont(fitted(big, 23, right - x, t, low=18))
        line(p, QRectF(x, r.top() + 9, right - x, 30), big)
        p.setFont(text_font(16))
        line(p, QRectF(x, r.top() + 38, right - x, 22), small)
