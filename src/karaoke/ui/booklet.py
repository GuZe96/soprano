"""Il libretto da stampare: tutti i brani per artista, con il codice da dire a chi sta al computer."""
from __future__ import annotations

from itertools import groupby

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QPageSize, QPainter, QPdfWriter

from karaoke.i18n import tr
from karaoke.library.covers import norm
from karaoke.library.db import Song, artist_key, song_code
from karaoke.ui.branding import BLUE, RED, WHITE, draw_s
from karaoke.ui.looks import line
from karaoke.ui.theme import SIGN_FONT, make_font

W, H = 595, 842  # A4 in punti
HEAD, MARGIN, GUTTER, FOOT = 108, 30, 24, 34
ARTIST, SONG = 19, 16.5  # altezza delle righe
INK, CODE = QColor("#141414"), QColor("#c8141b")


def _header(p: QPainter) -> None:
    p.fillRect(QRectF(0, 0, W, HEAD), QColor(RED))
    p.save()
    p.translate(MARGIN, 12)
    p.scale(0.46, 0.46)
    draw_s(p, WHITE, BLUE)
    p.restore()
    p.setPen(QColor(WHITE))
    p.setFont(make_font(SIGN_FONT, 36, weight=900, width=112))
    p.drawText(QRectF(MARGIN + 45, 8, 400, 52), Qt.AlignLeft | Qt.AlignVCenter, "oprano")
    p.setFont(make_font(SIGN_FONT, 19, weight=800))
    p.drawText(QRectF(MARGIN, 64, W - 2 * MARGIN, 30), Qt.AlignLeft | Qt.AlignVCenter, tr("Scegli la canzone e di' il codice a chi sta al computer"))


def write_booklet(path: str, songs: list[Song]) -> None:
    pdf = QPdfWriter(path)
    pdf.setPageSize(QPageSize(QPageSize.A4))
    pdf.setPageMargins(QMarginsF())
    pdf.setTitle("Soprano")
    pdf.setResolution(300)
    p = QPainter()
    if not p.begin(pdf):
        raise OSError(tr("il file è aperto in un altro programma, o la cartella non si può scrivere"))
    p.scale(pdf.width() / W, pdf.height() / H)
    col = (W - 2 * MARGIN - GUTTER) / 2
    page, side, top = 1, 0, HEAD + 16
    y = top
    _header(p)

    def footer() -> None:
        p.setPen(QColor("#5d5a50"))
        p.setFont(make_font(SIGN_FONT, 10, weight=600))
        p.drawText(QRectF(MARGIN, H - FOOT, W - 2 * MARGIN, 16), Qt.AlignRight | Qt.AlignVCenter, str(page))

    def room(needed: float) -> None:
        """Se non ci sta si passa alla colonna, o alla pagina, dopo."""
        nonlocal page, side, y, top
        if y + needed <= H - FOOT:
            return
        side += 1
        if side == 2:
            footer()
            pdf.newPage()
            page, side, top = page + 1, 0, MARGIN
        y = top

    songs = sorted(songs, key=lambda s: (artist_key(s.artist), norm(s.title)))
    for _key, group in groupby(songs, key=lambda s: artist_key(s.artist)):
        group = list(group)
        for i, s in enumerate(group):
            room(SONG if i else ARTIST + SONG + 4)  # il nome dell'artista non resta da solo in fondo
            x = MARGIN + side * (col + GUTTER)
            if not i:
                y += 4
                p.setPen(INK)
                p.setFont(make_font(SIGN_FONT, 14, weight=900, width=112))
                line(p, QRectF(x, y, col, ARTIST), s.artist or tr("Senza artista"))
                y += ARTIST
            p.setPen(CODE)
            p.setFont(make_font(SIGN_FONT, 13, weight=900, width=108))
            line(p, QRectF(x, y, 38, SONG), song_code(s.code))
            p.setPen(INK)
            p.setFont(make_font(SIGN_FONT, 13, weight=500))
            line(p, QRectF(x + 38, y, col - 38, SONG), s.title)
            y += SONG
    footer()
    p.end()
