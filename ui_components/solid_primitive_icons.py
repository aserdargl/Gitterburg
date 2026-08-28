"""Small technical icons for solid primitive commands."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

from services.solid_primitive_constants import SOLID_BOX, SOLID_CYLINDER

ICON_CANVAS_SIZE = 32
ICON_STROKE_WIDTH = 1.6
ICON_COLOR = "#243746"


def solid_primitive_icon(kind: str) -> QIcon:
    """Return a restrained line icon for one primitive kind."""
    pixmap = QPixmap(ICON_CANVAS_SIZE, ICON_CANVAS_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = _painter(pixmap)
    _draw_box(painter) if kind == SOLID_BOX else _draw_round(painter, kind)
    painter.end()
    return QIcon(pixmap)


def _painter(pixmap: QPixmap) -> QPainter:
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(ICON_COLOR), ICON_STROKE_WIDTH))
    return painter


def _draw_box(painter: QPainter) -> None:
    painter.drawRect(QRectF(7, 10, 15, 14))
    painter.drawPolygon(QPolygonF((QPointF(7, 10), QPointF(13, 5), QPointF(27, 9), QPointF(22, 10))))
    painter.drawLine(QPointF(22, 10), QPointF(27, 9))
    painter.drawLine(QPointF(27, 9), QPointF(27, 21))
    painter.drawLine(QPointF(27, 21), QPointF(22, 24))


def _draw_round(painter: QPainter, kind: str) -> None:
    if kind == SOLID_CYLINDER:
        _draw_cylinder(painter)
        return
    painter.drawEllipse(QRectF(6, 6, 20, 20))
    painter.drawArc(QRectF(10, 6, 12, 20), 90 * 16, 180 * 16)
    painter.drawArc(QRectF(6, 11, 20, 10), 0, 360 * 16)


def _draw_cylinder(painter: QPainter) -> None:
    painter.drawEllipse(QRectF(7, 5, 18, 7))
    painter.drawLine(QPointF(7, 8.5), QPointF(7, 23))
    painter.drawLine(QPointF(25, 8.5), QPointF(25, 23))
    painter.drawArc(QRectF(7, 19.5, 18, 7), 180 * 16, 180 * 16)
    painter.drawArc(QRectF(7, 19.5, 18, 7), 0, 180 * 16)
