"""Paint the common inspector disclosure header without native title glyphs."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF

from constants import (
    C_BG_PANEL, C_BG_SOFT, C_BORDER, C_TEXT_BLUE, COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT,
    COLLAPSIBLE_GROUP_TITLE_TEXT_COLOR,
)
from .section_header_constants import (
    HEADER_ARROW_CENTER, HEADER_ARROW_HALF_SIZE, HEADER_BORDER_INSET,
    HEADER_END_INSET, HEADER_FONT_SIZE, HEADER_PEN_WIDTH, HEADER_RADIUS,
    HEADER_TEXT_INSET,
)


def paint_section_header(group, title: str, hovered: bool, *, show_arrow: bool = True) -> None:
    """Draw a stable header with disclosure, elided text, and keyboard focus."""
    painter = QPainter(group)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, group.width(), COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT)
    painter.setPen(QPen(QColor(C_BORDER), HEADER_BORDER_INSET))
    painter.setBrush(QColor(C_BG_SOFT if hovered else C_BG_PANEL))
    inset = HEADER_BORDER_INSET
    painter.drawRoundedRect(rect.adjusted(inset, inset, -inset, -inset), HEADER_RADIUS, HEADER_RADIUS)
    _paint_label(painter, rect, title)
    if show_arrow:
        _paint_arrow(painter, rect, group.isChecked())
    if group.hasFocus():
        _paint_focus(painter, rect)
    painter.end()


def _paint_label(painter, rect, title):
    font = painter.font()
    font.setPixelSize(HEADER_FONT_SIZE)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor(COLLAPSIBLE_GROUP_TITLE_TEXT_COLOR))
    text_rect = rect.adjusted(HEADER_TEXT_INSET, 0, -HEADER_END_INSET, 0)
    text = painter.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, int(text_rect.width()))
    painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


def _paint_arrow(painter, rect, expanded):
    x, y, size = HEADER_ARROW_CENTER, rect.center().y(), HEADER_ARROW_HALF_SIZE
    points = ((x-size, y-size/2), (x, y+size/2), (x+size, y-size/2)) if expanded else (
        (x-size/2, y-size), (x+size/2, y), (x-size/2, y+size))
    pen = QPen(QColor(C_TEXT_BLUE), HEADER_PEN_WIDTH)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(QPolygonF([QPointF(*point) for point in points]))


def _paint_focus(painter, rect):
    painter.setPen(QPen(QColor(C_TEXT_BLUE), HEADER_BORDER_INSET))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    inset = HEADER_BORDER_INSET
    painter.drawRoundedRect(rect.adjusted(inset, inset, -inset, -inset), HEADER_RADIUS, HEADER_RADIUS)
