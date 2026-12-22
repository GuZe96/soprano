"""Icone semplici disegnate in codice (al posto di emoji e simboli di testo), nel colore del tema."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def star_path(cx: float, cy: float, r: float) -> QPainterPath:
    import math
    path = QPainterPath()
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pt = QPointF(cx + rr * math.cos(ang), cy + rr * math.sin(ang))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path


def draw_star(p: QPainter, cx: float, cy: float, r: float, color: QColor) -> None:
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(star_path(cx, cy, r))
    p.restore()


def icon(name: str, color: str, size: int = 28) -> QIcon:
    pm = QPixmap(size * 2, size * 2)  # il doppio: resta nitida sugli schermi ad alta densità
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size * 2
    c = QColor(color)
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    if name == "play":
        path = QPainterPath()
        path.moveTo(s * 0.32, s * 0.2)
        path.lineTo(s * 0.8, s * 0.5)
        path.lineTo(s * 0.32, s * 0.8)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "pause":
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.2, s * 0.17, s * 0.6), 3, 3)
        p.drawRoundedRect(QRectF(s * 0.57, s * 0.2, s * 0.17, s * 0.6), 3, 3)
    elif name == "check":
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, s * 0.17, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
        p.drawPolyline([QPointF(s * 0.14, s * 0.52), QPointF(s * 0.4, s * 0.78), QPointF(s * 0.86, s * 0.22)])
    elif name in ("up", "down"):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, s * 0.11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        y1, y2 = (0.62, 0.38) if name == "up" else (0.38, 0.62)
        p.drawPolyline([QPointF(s * 0.28, s * y1), QPointF(s * 0.5, s * y2), QPointF(s * 0.72, s * y1)])
    elif name in ("mic", "mic_off"):
        p.drawRoundedRect(QRectF(s * 0.37, s * 0.1, s * 0.26, s * 0.48), s * 0.13, s * 0.13)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, s * 0.08, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(s * 0.25, s * 0.22, s * 0.5, s * 0.5), 180 * 16, 180 * 16)
        p.drawLine(QPointF(s * 0.5, s * 0.72), QPointF(s * 0.5, s * 0.88))
        p.drawLine(QPointF(s * 0.34, s * 0.88), QPointF(s * 0.66, s * 0.88))
        if name == "mic_off":
            p.drawLine(QPointF(s * 0.16, s * 0.12), QPointF(s * 0.84, s * 0.84))
    elif name == "plus":
        p.setPen(QPen(c, s * 0.11, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(s * 0.5, s * 0.25), QPointF(s * 0.5, s * 0.75))
        p.drawLine(QPointF(s * 0.25, s * 0.5), QPointF(s * 0.75, s * 0.5))
    elif name == "close":
        p.setPen(QPen(c, s * 0.13, Qt.SolidLine, Qt.FlatCap))
        p.drawLine(QPointF(s * 0.2, s * 0.2), QPointF(s * 0.8, s * 0.8))
        p.drawLine(QPointF(s * 0.8, s * 0.2), QPointF(s * 0.2, s * 0.8))
    elif name == "star":
        p.drawPath(star_path(s / 2, s / 2 + s * 0.03, s * 0.42))
    p.end()
    return QIcon(pm)
