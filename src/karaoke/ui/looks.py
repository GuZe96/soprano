"""Il disegno delle grafiche: brani, coda, chi canta, miniature. Coda e microfono del juke-box stanno in delegates.py e
queue_panel.py."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap

from karaoke.library.covers import norm
from karaoke.ui.icons import draw_star
from karaoke.ui.theme import Theme, fitted, hand_font, text_font, title_font

V = Qt.AlignVCenter
TAPE_STRIPES = (("#e4572e", "#f2a33a", "#7a3b1d"), ("#1d4f91", "#48a6c9", "#b9dfe8"),
                ("#20744a", "#8cbf3f", "#e7d84b"), ("#7b2d8b", "#d94a8c", "#f3a6b8"))
POST_INKS = ("#ffe81f", "#ff6fa3", "#ffffff", "#63d6f2", "#ff9a3d", "#8ff03c", "#ffffff")
POST_FADE = ((0.0, "#ff3d7f"), (0.24, "#ff8a1f"), (0.5, "#ffe81f"), (1.0, "#8ff03c"))
TAB_COLORS = ("#d42a24", "#a85a00", "#7d6b00", "#247a3a", "#0b7582", "#1f5fae", "#5a3fc0", "#8a2f9e", "#b81f70", "#444b5c")


@dataclass
class Row:
    """Un brano da disegnare."""
    number: int  # non cambia con la ricerca: dà sempre lo stesso colore allo stesso brano
    index: int
    fav: bool
    artist: str
    title: str
    kind: str
    code: str
    sel: bool
    hover: bool
    art: QPixmap | None = None
    letter: str = ""  # iniziale, solo sul primo brano di ogni lettera
    button: str = ""  # vista semplice: cosa fa il tasto sulla riga
    note: str = ""  # «senza parole»


def initial(title: str) -> str:
    """Linguetta del Librone: A-Z, oppure # per cifre e altri alfabeti."""
    n = norm(title)
    return n[0].upper() if n and n[0].isalpha() else "#"


def line(p: QPainter, rect: QRectF, text: str, align=Qt.AlignLeft) -> None:
    p.drawText(rect, align | V, p.fontMetrics().elidedText(text, Qt.ElideRight, int(rect.width())))


def stage_brush(t: Theme, w: float) -> QBrush:
    """Fondo della finestra karaoke e della serata."""
    if t.look != "post":
        return QBrush(QColor(t.cab))
    g = QLinearGradient(0, 0, w, 0)
    for at, color in POST_FADE:
        g.setColorAt(at, QColor(color))
    return QBrush(g)


# ------------------------------------------------------------------ brani
def _juke_strip(p: QPainter, r: QRectF, t: Theme, s: Row) -> None:
    """Etichetta di carta: il codice, il titolo e sotto l'artista."""
    r = r.adjusted(4, 4, -4, -4)
    tab, body = QRectF(r.left(), r.top(), 39, r.height()), r.adjusted(39, 0, 0, 0)
    p.fillRect(tab, QColor(t.side if s.sel else t.ink))
    p.fillRect(body, QColor(t.side if s.sel else "#ffffff" if s.hover else t.paper))
    p.setPen(QColor(t.on_side if s.sel else t.on_cab))
    p.setFont(fitted(s.code, 17, tab.width() - 6, t))
    p.drawText(tab, Qt.AlignCenter, s.code)
    title, artist = body.adjusted(9, 0, -9, -22), body.adjusted(9, 32, -9, 0)
    p.fillRect(QRectF(body.left(), title.bottom(), body.width(), 2), QColor(t.accent))
    if s.fav:
        draw_star(p, title.left() + 8, title.center().y(), 8, QColor(t.accent))
        title.adjust(20, 0, -20, 0)  # anche a destra: il titolo resta al centro
    p.setPen(QColor(t.on_side if s.sel else t.ink))
    p.setFont(fitted(s.title, 15, title.width(), t, low=11))
    line(p, title, s.title, Qt.AlignHCenter)
    text = " · ".join(x for x in (s.artist, s.note) if x)
    p.setFont(fitted(text, 14, artist.width(), t, "text", low=11))
    line(p, artist, text, Qt.AlignHCenter)


def _tape_row(p: QPainter, r: QRectF, t: Theme, s: Row) -> None:
    r = r.adjusted(4, 3, -4, -3)
    p.fillRect(r, QColor("#ffffff" if s.sel or s.hover else t.paper))
    x = r.left()
    if s.art:
        side = min(s.art.width(), s.art.height())
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(QRectF(x, r.top(), r.height(), r.height()), s.art,
                     QRectF((s.art.width() - side) / 2, (s.art.height() - side) / 2, side, side))
        x += r.height()
    for i, color in enumerate(TAPE_STRIPES[s.number % len(TAPE_STRIPES)]):
        p.fillRect(QRectF(r.right() - 30 + 10 * i, r.top(), 10, r.height()), QColor(color))
    right = r.right() - 38
    p.setPen(QColor(t.ink))
    p.setFont(title_font(14))
    p.drawText(QRectF(x + 8, r.top(), 42, r.height()), Qt.AlignLeft | V, s.code)
    x += 52
    if s.fav:
        draw_star(p, x + 5, r.center().y(), 7, QColor("#a13108"))
        x += 16
    p.setFont(text_font(13))
    aw = min(p.fontMetrics().horizontalAdvance(s.artist) + 2, (right - x) * 0.42)
    line(p, QRectF(right - aw, r.top(), aw, r.height()), s.artist, Qt.AlignRight)
    p.setPen(QColor("#16213f"))
    p.setFont(hand_font(17))
    line(p, QRectF(x, r.top(), right - aw - 10 - x, r.height()), s.title)
    if s.sel:
        p.setPen(QPen(QColor(t.accent), 4))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)


def tint(color: str, over: str, amount: float) -> QColor:
    """Un po' di `color` sopra `over`."""
    a, b = QColor(color), QColor(over)
    return QColor(*(round(x * amount + y * (1 - amount)) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def sing_rect(r: QRectF) -> QRectF:
    """Il tasto sulla riga nella vista semplice: sempre largo uguale, così non si sposta quando cambia scritta."""
    return QRectF(r.right() - 24 - 150, r.center().y() - 19, 150, 38)


def _simple_row(p: QPainter, r: QRectF, t: Theme, s: Row) -> None:
    """Vista semplice, uguale in tutte le grafiche: titolo, artista e un tasto."""
    on = s.sel or s.hover
    p.fillRect(r, tint(t.ink, t.paper, 0.13 if s.sel else 0.06 if s.hover else 0))
    p.fillRect(QRectF(r.left(), r.bottom() - 1, r.width(), 1), tint(t.ink, t.paper, 0.2))
    b = sing_rect(r)
    if on:
        p.fillRect(b, QColor(t.accent))
    else:
        p.setPen(QPen(tint(t.ink, t.paper, 0.45), 2))
        p.drawRect(b.adjusted(1, 1, -1, -1))
    p.setPen(QColor(t.on_accent if on else t.ink))
    p.setFont(fitted(s.button, 16, b.width() - 16, t))
    p.drawText(b, Qt.AlignCenter, s.button)
    x, right = r.left() + 24, b.left() - 18
    if s.fav:
        draw_star(p, x + 9, r.top() + 21, 9, QColor(t.cab if t.look == "book" else t.accent))  # il giallo sul bianco non si vede
        x += 26
    p.setPen(QColor(t.ink))
    p.setFont(fitted(s.title, 20, right - x, t, low=16))
    line(p, QRectF(x, r.top() + 7, right - x, 28), s.title)
    p.setPen(QColor(t.muted))
    p.setFont(text_font(15, t=t))
    line(p, QRectF(r.left() + 24, r.top() + 34, right - r.left() - 24, 21), " · ".join(x for x in (s.artist, s.note) if x))


def _tele_row(p: QPainter, r: QRectF, t: Theme, s: Row) -> None:
    if s.sel or s.hover:
        p.fillRect(r, QColor("#ffffff" if s.sel else "#000000"))
    one = QColor(t.cab) if s.sel else None  # sulla riga scelta tutto è blu
    p.setFont(text_font(17, t=t))
    p.setPen(one or QColor(t.accent))
    p.drawText(QRectF(r.left() + 10, r.top(), 46, r.height()), Qt.AlignLeft | V, s.code)
    p.setPen(one or QColor("#ffffff"))
    p.drawText(QRectF(r.right() - 66, r.top(), 56, r.height()), Qt.AlignRight | V, s.kind)
    x, right = r.left() + 58, r.right() - 76
    if s.fav:
        draw_star(p, x + 8, r.center().y(), 8, one or QColor(t.accent))
        x += 22
    fm = p.fontMetrics()
    aw = min(fm.horizontalAdvance(s.artist) + 2, (right - x) * 0.4)
    tw = min(fm.horizontalAdvance(s.title) + 2, right - aw - x - 8)
    line(p, QRectF(x, r.top(), tw, r.height()), s.title)
    dots = int((right - aw - x - tw - 12) // fm.horizontalAdvance("."))
    if dots > 0:
        p.drawText(QRectF(x, r.top(), right - aw - 6 - x, r.height()), Qt.AlignRight | V, "." * dots)
    p.setPen(one or QColor(t.muted))
    line(p, QRectF(right - aw, r.top(), aw, r.height()), s.artist, Qt.AlignRight)


def _post_tile(p: QPainter, r: QRectF, t: Theme, s: Row) -> None:
    r = r.adjusted(5, 5, -5, -5)
    p.fillRect(r, QColor(POST_INKS[s.number % len(POST_INKS)]).lighter(112 if s.hover else 100))
    ink = QColor(t.ink)
    p.setPen(ink)
    x, w = r.left() + 12, r.width() - 24
    p.setFont(title_font(15, t))
    p.drawText(QRectF(x, r.top() + 8, w, 20), Qt.AlignLeft | V, s.code)
    p.setFont(text_font(12, True))
    p.drawText(QRectF(x, r.top() + 8, w, 20), Qt.AlignRight | V, s.kind)
    if s.fav:
        draw_star(p, r.center().x(), r.top() + 18, 8, ink)
    area = QRectF(x, r.top() + 32, w, r.height() - 72)
    flags = Qt.AlignLeft | V | Qt.TextWordWrap
    title = s.title.upper()
    for px in (30, 26, 22, 19, 16):
        p.setFont(title_font(px, t))
        need = p.fontMetrics().boundingRect(area.toRect(), flags, title)
        if need.height() <= area.height() and need.width() <= area.width():
            p.drawText(area, flags, title)
            break
    else:
        line(p, area, title)
    p.fillRect(QRectF(x, r.bottom() - 36, w, 4), ink)
    p.setFont(text_font(13, True))
    line(p, QRectF(x, r.bottom() - 29, w, 22), s.artist.upper())
    if s.sel:
        p.setPen(QPen(ink, 6, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r.adjusted(2, 2, -2, -2))


def _book_row(p: QPainter, r: QRectF, t: Theme, s: Row) -> None:
    g = QLinearGradient(r.left(), 0, r.left() + 34, 0)
    g.setColorAt(0, QColor("#b9c1d4"))
    g.setColorAt(1, QColor("#ffffff"))
    p.fillRect(r, QColor("#ffffff"))
    p.fillRect(QRectF(r.left(), r.top(), 34, r.height()), g)
    if s.index % 5 == 2:  # fori degli anelli
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.cab))
        p.drawEllipse(QPointF(r.left() + 20, r.center().y()), 8, 8)
    x, right = r.left() + 88, r.right() - 12
    if s.sel or s.hover:
        p.fillRect(QRectF(x - 8, r.top() + 2, right - x + 14, r.height() - 4), QColor(t.accent if s.sel else "#eef1f8"))
    p.fillRect(QRectF(x - 8, r.bottom() - 1, right - x + 14, 1), QColor("#cfd5e2"))
    p.setPen(QColor(t.cab))
    if s.letter:
        p.setFont(title_font(27, t))
        p.drawText(QRectF(r.left() + 40, r.top(), 34, r.height()), Qt.AlignCenter, s.letter)
    p.setFont(text_font(14, True, t))
    p.drawText(QRectF(x, r.top(), 42, r.height()), Qt.AlignLeft | V, s.code)
    x += 46
    p.setPen(QColor(t.muted))
    p.setFont(text_font(12, t=t))
    p.drawText(QRectF(right - 44, r.top(), 44, r.height()), Qt.AlignRight | V, s.kind)
    right -= 54
    if s.fav:
        draw_star(p, right - 8, r.center().y(), 7, QColor(t.cab))
    right -= 22
    mid = x + (right - x) * 0.58
    p.setFont(text_font(14, t=t))
    line(p, QRectF(mid, r.top(), right - mid, r.height()), s.artist)
    p.setPen(QColor(t.ink))
    p.setFont(text_font(15, True, t))
    line(p, QRectF(x, r.top(), mid - x - 10, r.height()), s.title)


ROWS = {  # larghezza minima (0 = tutta la riga), altezza, disegno
    "simple": (0, 62, _simple_row),
    "juke": (234, 62, _juke_strip),
    "tape": (330, 49, _tape_row),
    "tele": (0, 30, _tele_row),
    "post": (185, 188, _post_tile),
    "book": (0, 34, _book_row),
}


# ------------------------------------------------------------------ coda
@dataclass(frozen=True)
class QueueStyle:
    rule: str
    rule_h: int
    number: str
    name: str
    sub: str
    sel: str  # fondo della riga scelta
    sel_ink: str
    hover: str
    card: str = ""  # bigliettino (Librone)


QUEUES = {
    "juke": QueueStyle("", 0, "", "", "", "", "", ""),  # il filo: delegates.QueueDelegate
    "tape": QueueStyle("#55595c", 2, "#f6c500", "#ffffff", "#e3e3df", "#f4f1e6", "#191919", "#20ffffff"),
    "tele": QueueStyle("#3b43e0", 2, "#ffff3c", "#ffffff", "#44ffff", "#ffffff", "#0a12b4", "#000000"),
    "post": QueueStyle("#111111", 5, "#111111", "#111111", "#111111", "#ffffff", "#111111", "#5affffff"),
    "book": QueueStyle("", 0, "#1c47c2", "#1230a0", "#10131c", "#ffec5c", "#10131c", "#eef1f8", "#ffffff"),
}


# ------------------------------------------------------------------ chi canta
def paint_now(p: QPainter, w: float, h: float, t: Theme, caption: str, singer: str, title: str, angle: float) -> None:
    draw = {"tape": _tape_now, "tele": _tele_now, "post": _post_now, "book": _book_now}[t.look]
    draw(p, w, h, t, caption, singer, title, angle)


def wrapped(p: QPainter, rect: QRectF, text: str) -> int:
    """Su più righe se ci stanno, altrimenti una sola tagliata. Ritorna l'altezza usata."""
    flags = Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap
    used = p.fontMetrics().boundingRect(rect.toRect(), flags, text).height()
    if used <= rect.height():
        p.drawText(rect, flags, text)
        return used
    line(p, QRectF(rect.left(), rect.top(), rect.width(), p.fontMetrics().height()), text)
    return p.fontMetrics().height()


def _tape_now(p, w, h, t, caption, singer, title, angle) -> None:
    p.fillRect(QRectF(0, 0, w, h), QColor("#1a1b1c"))
    p.setPen(QColor(t.accent))
    p.setFont(text_font(15, True))
    p.drawText(QRectF(24, 16, w - 48, 24), Qt.AlignLeft | V, caption)
    p.setPen(Qt.NoPen)
    shell = QRectF(22, 50, w - 44, 246)
    p.setBrush(QColor("#e9e6da"))
    p.drawRoundedRect(shell, 12, 12)
    label = shell.adjusted(16, 14, -16, -62)
    p.setBrush(QColor("#ffffff"))
    p.drawRoundedRect(label, 5, 5)
    mid = shell.center().x()
    for i, color in enumerate(TAPE_STRIPES[0]):
        p.fillRect(QRectF(label.left(), label.top() + 86 + 20 * i, label.width(), 20), QColor(color))
    window = QRectF(mid - 104, label.top() + 82, 208, 68)
    p.setBrush(QColor("#191919"))
    p.drawRoundedRect(window, 10, 10)
    for x, spool, turns in ((mid - 70, 31, 1.0), (mid + 70, 26, 1.3)):
        p.save()
        p.translate(x, window.center().y())
        p.setBrush(QColor("#7a3b1d"))
        p.drawEllipse(QPointF(0, 0), spool, spool)
        p.setBrush(QColor("#f4f1e6"))
        p.drawEllipse(QPointF(0, 0), 21, 21)
        p.rotate(angle * turns)
        p.setBrush(QColor("#191919"))
        for _ in range(6):
            p.rotate(60)
            p.drawRect(QRectF(-2.5, 10, 5, 8))
        p.restore()
    p.setBrush(QColor("#d2cec0"))
    p.drawPolygon([QPointF(mid - 100, shell.bottom()), QPointF(mid - 88, shell.bottom() - 42),
                   QPointF(mid + 88, shell.bottom() - 42), QPointF(mid + 100, shell.bottom())])
    p.setBrush(QColor("#1a1b1c"))
    for dx in (-62, -24, 24, 62):
        p.drawEllipse(QPointF(mid + dx, shell.bottom() - 17), 6, 6)
    tw = label.width() - 28
    p.setPen(QColor("#16213f"))
    p.setFont(fitted(singer, 32, tw, kind="hand", low=18))
    line(p, QRectF(label.left() + 14, label.top() + 2, tw, 54), singer)
    p.setPen(QColor(t.ink))
    p.setFont(text_font(13, True))
    line(p, QRectF(label.left() + 14, label.top() + 56, tw, 22), title)


def _tele_now(p, w, h, t, caption, singer, title, _angle) -> None:
    p.fillRect(QRectF(0, 0, w, h), QColor(t.side))
    p.fillRect(QRectF(0, 0, w, 46), QColor("#e8261c"))
    p.setPen(QColor("#ffffff"))
    p.setFont(text_font(20, t=t))
    tw = w - 44
    line(p, QRectF(22, 0, tw, 46), caption.upper())
    p.setFont(fitted(singer, 64, tw, t, low=22))
    line(p, QRectF(22, 62, tw, 110), singer)
    p.setPen(QColor(t.muted))
    p.setFont(text_font(20, t=t))
    wrapped(p, QRectF(22, 184, tw, 110), title)


def _post_now(p, w, h, t, caption, singer, title, _angle) -> None:
    p.setPen(QColor(t.ink))  # il fondo sfumato è quello del pannello
    tw = w - 44
    p.setFont(title_font(20, t))
    line(p, QRectF(22, 16, tw, 30), caption)
    name = singer.upper()
    p.setFont(fitted(name, 104, tw, t, low=26))
    line(p, QRectF(22, 48, tw, 150), name)
    p.fillRect(QRectF(22, 204, tw, 8), QColor(t.ink))
    artist, _, song = title.partition(" - ")
    p.setFont(title_font(22, t))
    wrapped(p, QRectF(22, 220, tw, 64), (song or title).upper())
    if song:
        p.setFont(text_font(14, True))
        line(p, QRectF(22, 286, tw, 22), artist.upper())


def _book_now(p, w, h, t, caption, singer, title, _angle) -> None:
    slip = QRectF(22, 24, w - 44, h - 46)
    p.fillRect(slip.translated(6, 6), QColor(t.well))
    p.fillRect(slip, QColor(t.accent))
    x, tw = slip.left() + 18, slip.width() - 36
    p.setPen(QColor(t.on_accent))
    p.setFont(text_font(15, True, t))
    line(p, QRectF(x, slip.top() + 14, tw, 24), caption)
    for y in (126, 222):
        p.fillRect(QRectF(x, slip.top() + y, tw, 1), QColor("#8f8220"))
    p.setPen(QColor("#1230a0"))
    p.setFont(fitted(singer, 50, tw, kind="hand", low=20))
    line(p, QRectF(x, slip.top() + 42, tw, 82), singer)
    p.setPen(QColor(t.on_accent))
    p.setFont(text_font(18, True, t))
    wrapped(p, QRectF(x, slip.top() + 138, tw, 80), title)


# ------------------------------------------------------------------ menu «Grafica»
def miniature(t: Theme) -> QIcon:
    """La console in piccolo, per scegliere a colpo d'occhio."""
    pm = QPixmap(144, 92)
    pm.fill(QColor(t.cab))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)

    def box(x, y, w, h, color):
        p.fillRect(QRectF(x, y, w, h), QColor(color))

    if t.look == "juke":
        box(8, 14, 84, 60, t.well)
        for i in range(4):
            x, y = 12 + 40 * (i % 2), 18 + 28 * (i // 2)
            box(x, y, 36, 24, t.paper)
            box(x, y, 9, 24, t.ink)
            box(x + 9, y + 15, 27, 3, t.accent)
        box(102, 6, 34, 9, t.on_cab)
        p.setPen(QPen(QColor(t.on_cab), 3))
        p.drawLine(QPointF(105, 40), QPointF(105, 80))
        p.drawLine(QPointF(105, 40), QPointF(126, 28))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.side))
        p.drawEllipse(QPointF(130, 26), 7, 7)
        for i in range(3):
            box(112, 42 + 12 * i, 26, 5, t.on_cab)
        box(0, 80, 144, 12, t.ink)
        box(6, 82, 14, 8, t.accent)
    elif t.look == "tape":
        box(8, 14, 84, 60, t.well)
        for i in range(5):
            box(11, 17 + 11 * i, 78, 9, t.paper)
            box(16, 20 + 11 * i, 34, 3, "#16213f")
            for j, color in enumerate(TAPE_STRIPES[i % 4]):
                box(77 + 4 * j, 17 + 11 * i, 4, 9, color)
        box(100, 0, 44, 80, t.side)
        box(105, 10, 34, 24, "#e9e6da")
        box(111, 17, 22, 9, "#191919")
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(116, 21.5), 3, 3)
        p.drawEllipse(QPointF(128, 21.5), 3, 3)
        box(0, 80, 144, 12, "#191919")
        box(6, 82, 12, 7, t.accent)
    elif t.look == "tele":
        box(8, 14, 84, 8, t.accent)
        for i in range(6):
            y = 27 + 8 * i
            if i == 1:
                box(8, y - 2, 84, 8, "#ffffff")
            for x, w, color in ((10, 8, t.accent), (22, 30, "#ffffff"), (66, 24, t.muted)):
                box(x, y, w, 4, t.cab if i == 1 else color)
        box(100, 0, 44, 10, "#e8261c")
        box(104, 16, 34, 14, "#ffffff")
        box(100, 40, 44, 8, t.muted)
        for i, color in enumerate(("#ff4b42", "#4dff5e", t.accent, t.muted)):
            box(4 + 35 * i, 82, 31, 7, color)
    elif t.look == "post":
        for i in range(6):
            x, y = 7 + 30 * (i % 3), 14 + 32 * (i // 3)
            box(x, y, 27, 29, POST_INKS[i])
            box(x + 3, y + 5, 21, 5, t.ink)
            box(x + 3, y + 12, 15, 5, t.ink)
            box(x + 3, y + 22, 21, 2, t.ink)
        g = QLinearGradient(0, 0, 0, 80)
        for at, color in POST_FADE:
            g.setColorAt(at, QColor(color))
        p.fillRect(QRectF(100, 0, 44, 80), g)
        box(105, 10, 34, 18, t.ink)
        box(0, 80, 144, 12, t.ink)
        box(6, 82, 12, 8, t.accent)
    else:
        box(8, 12, 80, 64, "#ffffff")
        box(8, 12, 7, 64, "#b9c1d4")
        for i in range(6):
            if i == 2:
                box(24, 15 + 10 * i, 60, 8, t.accent)
            box(27, 17 + 10 * i, 26, 4, t.ink)
            box(58, 17 + 10 * i, 20, 4, "#8b93a6")
            box(88, 12 + 10.6 * i, 7, 10.6, TAB_COLORS[i])
        box(104, 10, 36, 26, t.accent)
        box(104, 42, 36, 12, "#ffffff")
        box(104, 58, 36, 12, "#ffffff")
        box(0, 80, 144, 12, "#10131c")
    p.end()
    return QIcon(pm)
