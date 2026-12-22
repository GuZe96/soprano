"""Brani e coda, disegnati a mano: qui le etichette del juke-box, le altre grafiche in looks.py."""
from __future__ import annotations

import os
import re
from functools import lru_cache

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from karaoke.ui.icons import draw_star
from karaoke.ui.looks import QUEUES, ROWS, Row, initial, line, singer_font
from karaoke.ui.theme import DEFAULT, INK, MUTED, PAPER, Theme, get, text_font, title_font

_SONG = re.compile(r"^(★ )?(.*?)\s+\[([^\]]*)\]$")
_QUEUE = re.compile(r"^(\d+)\. (.*?): (.*?)\s+\(tonalità ([+-]?\d+)\)$")
_CODE = re.compile(r"([A-Z]{1,2})([1-9])")
COVER_ROLE = Qt.UserRole + 1  # percorso di cover.jpg
ART = 300  # lato in pixel: il disco è di 132, il doppio sugli schermi ingranditi


def song_code(song_id: int) -> str:
    """Codice dell'etichetta, come sui juke-box: A1…A9, B1… Viene dall'id: non cambia aggiungendo altri brani."""
    n, digit = divmod(song_id - 1, 9)
    letters = chr(65 + n % 26)
    if n >= 26:  # shortcut: i codici si ripetono oltre 6318 brani aggiunti, poi servono tre lettere
        letters = chr(65 + (n // 26 - 1) % 26) + letters
    return f"{letters}{digit + 1}"


def song_id(code: str) -> int | None:
    m = _CODE.fullmatch(code.strip().upper())
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return (n - 1) * 9 + int(m.group(2))


@lru_cache(maxsize=300)  # circa 100 MB: più di quante ne stanno su uno schermo grande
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


def draw_art(p: QPainter, art: QPixmap, rect: QRectF) -> None:
    """Copertina ritagliata al centro, quadrata."""
    side = min(art.width(), art.height())
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(rect, art, QRectF((art.width() - side) / 2, (art.height() - side) / 2, side, side))


def _parse(index) -> tuple[bool, str, str, str, str]:
    """(preferito, artista, titolo, tipo, codice)"""
    text = index.data(Qt.DisplayRole) or ""
    m = _SONG.match(text)
    fav, label, kind = (bool(m.group(1)), m.group(2), m.group(3)) if m else (False, text, "")
    artist, _, title = label.partition(" - ")
    if not title:
        artist, title = "", label
    sid = index.data(Qt.UserRole)
    return fav, artist, title, kind, song_code(sid) if sid else ""


class _Base(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme: Theme = get(DEFAULT)


class TileDelegate(_Base):
    """Etichetta: codice (o copertina con il codice), titolo, artista fra due righe colorate."""
    MIN_W, H, GAP = 250, 104, 4

    def sizeHint(self, option, index) -> QSize:
        min_w, h = ROWS[self.theme.look][:2] if self.theme.look in ROWS else (self.MIN_W, self.H)
        w = option.widget.viewport().width() - 16 if option.widget is not None else self.MIN_W  # Qt tiene posto per la barra
        return QSize(w // max(1, w // min_w) if min_w else w, h)

    def paint(self, p: QPainter, opt, index) -> None:
        p.save()
        fav, artist, title, kind, code = _parse(index)
        t = self.theme
        hover = bool(opt.state & QStyle.State_MouseOver)
        if t.look in ROWS:
            n, letter = index.row(), ""
            if t.look == "book":
                letter = initial(title)
                if n and initial(_parse(index.siblingAtRow(n - 1))[2]) == letter:
                    letter = ""
            ROWS[t.look][2](p, QRectF(opt.rect), t, Row(
                index.data(Qt.UserRole) or 0, n, fav, artist, title, kind, code, bool(opt.state & QStyle.State_Selected),
                hover, load_art(index.data(COVER_ROLE)) if t.look == "tape" else None, letter))
            p.restore()
            return
        g = self.GAP
        r = QRectF(opt.rect).adjusted(g, g, -g, -g)
        p.fillRect(r, QColor("#ffffff" if hover else PAPER))
        art = load_art(index.data(COVER_ROLE))
        left = QRectF(r.left(), r.top(), r.height() if art else 46, r.height())
        tag = left
        if art:
            draw_art(p, art, left)
            p.setFont(title_font(14))
            tag = QRectF(left.left(), left.bottom() - 24, p.fontMetrics().horizontalAdvance(code) + 12, 24)
        p.fillRect(tag, QColor(INK))
        p.setFont(title_font(17 if not art and len(code) < 3 else 14))
        p.setPen(QColor("#ffffff"))
        p.drawText(tag, Qt.AlignCenter, code)
        body = QRectF(left.right(), r.top(), r.right() - left.right(), r.height())
        band = QRectF(body.left(), body.bottom() - 36, body.width(), 27)
        for y in (band.top() - 3, band.bottom()):
            p.fillRect(QRectF(band.left(), y, band.width(), 3), QColor(t.accent))
        area = QRectF(body.left() + 8, body.top() + 4, body.width() - 16, body.height() - 46)
        p.setPen(QColor(INK))
        for px in (16, 15, 14, 13):  # il titolo sta su due righe al massimo
            p.setFont(title_font(px))
            need = p.fontMetrics().boundingRect(area.toRect(), Qt.AlignCenter | Qt.TextWordWrap, title)
            if need.height() <= area.height() and need.width() <= area.width():
                p.drawText(area, Qt.AlignCenter | Qt.TextWordWrap, title)
                break
        else:
            line(p, area, title, Qt.AlignHCenter)
        p.setFont(text_font(12))
        p.setPen(QColor(MUTED))
        kw = p.fontMetrics().horizontalAdvance(kind)
        p.drawText(band.adjusted(0, 0, -8, 0), Qt.AlignRight | Qt.AlignVCenter, kind)
        x = band.left() + 8
        if fav:
            draw_star(p, x + 6, band.center().y(), 7.5, QColor(t.accent))
            x += 18
        p.setFont(text_font(13, True))
        p.setPen(QColor(INK))
        line(p, QRectF(x, band.top(), band.right() - 16 - kw - x, band.height()), artist)
        if opt.state & QStyle.State_Selected:
            p.setPen(QPen(QColor(t.side), 4))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
        p.restore()


class SongDelegate(_Base):
    """Elenco compatto: codice, titolo, artista, tipo."""
    H = 42

    def sizeHint(self, option, index) -> QSize:
        return QSize(100, self.H)

    def paint(self, p: QPainter, opt, index) -> None:
        p.save()
        fav, artist, title, kind, code = _parse(index)
        t = self.theme
        sel = bool(opt.state & QStyle.State_Selected)
        hover = bool(opt.state & QStyle.State_MouseOver)
        r = QRectF(opt.rect).adjusted(2, 1, -2, -1)
        p.fillRect(r, QColor((t.side if t.look == "juke" else t.accent) if sel else "#ffffff" if hover else PAPER))
        tag = QRectF(r.left(), r.top(), 50, r.height())
        p.fillRect(tag, QColor(INK))
        p.setPen(QColor("#ffffff"))
        p.setFont(title_font(14))
        p.drawText(tag, Qt.AlignCenter, code)
        p.setPen(QColor(INK))
        x, right = tag.right() + 12, r.right() - 60
        if fav:
            draw_star(p, right - 8, r.center().y(), 8, QColor(t.accent))
        p.setFont(text_font(12))
        p.drawText(QRectF(right, r.top(), 50, r.height()), Qt.AlignRight | Qt.AlignVCenter, kind)
        mid = x + (right - 24 - x) * 0.58
        p.setFont(title_font(14))
        line(p, QRectF(x, r.top(), mid - x - 10, r.height()), title)
        p.setFont(text_font(14))
        line(p, QRectF(mid, r.top(), right - 24 - mid, r.height()), artist)
        p.restore()


class QueueDelegate(_Base):
    H = 58

    def sizeHint(self, option, index) -> QSize:
        return QSize(100, self.H + 8 if self.theme.look == "book" else self.H)

    def paint(self, p: QPainter, opt, index) -> None:
        p.save()
        t, q = self.theme, QUEUES[self.theme.look]
        text = index.data(Qt.DisplayRole) or ""
        m = _QUEUE.match(text)
        n, who, label, tone = (m.group(1), m.group(2), m.group(3), int(m.group(4))) if m else ("", "", text, 0)
        r = QRectF(opt.rect)
        sel = bool(opt.state & QStyle.State_Selected)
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
        x, right = r.left() + 44, r.right() - 8
        if tone:
            p.setFont(title_font(13, t))
            p.drawText(QRectF(right - 40, r.top(), 40, r.height()), Qt.AlignRight | Qt.AlignVCenter, f"{tone:+d}")
            right -= 46
        artist, _, title = label.partition(" - ")
        if not title:
            artist, title = "", label
        singer = who if who != "—" else ""  # con il nome, il nome in grande; senza, il titolo
        p.setPen(name)
        p.setFont(singer_font(t)(17 if t.look in ("tape", "book") else 15))
        line(p, QRectF(x, r.top() + 5, right - x, 27), singer or title)
        p.setPen(sub)
        p.setFont(text_font(13, t=t))
        line(p, QRectF(x, r.top() + 30, right - x, 22), label if singer else artist)
        p.restore()
