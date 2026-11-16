"""Paint the common inspector disclosure header without native title glyphs."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF

from constants import (
    C_TEXT_BLUE, COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT,
    COLLAPSIBLE_GROUP_TITLE_TEXT_COLOR,
)
from .section_header_constants import (
    COMPACT_HEADER_HEIGHT,
    HEADER_ARROW_CENTER, HEADER_ARROW_HALF_SIZE, HEADER_BORDER_INSET,
    HEADER_END_INSET, HEADER_FONT_SIZE, HEADER_PEN_WIDTH, HEADER_RADIUS,
    HEADER_TEXT_INSET,
)
from .inspector_typography import INSPECTOR_MIN_FONT_PT


def paint_section_header(group, title: str, hovered: bool, *, show_arrow: bool = True, compact: bool = False) -> None:
    """Draw a stable header with disclosure, elided text, and keyboard focus."""
    painter = QPainter(group)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    height = COMPACT_HEADER_HEIGHT if compact else COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT
    rect = QRectF(0, 0, group.width(), height)
    painter.setPen(QPen(QColor("#3978BE" if hovered else "#A6B8CA"), HEADER_BORDER_INSET))
    painter.setBrush(QColor("#DCEEFF" if hovered else "#E5ECF4"))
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
    points = font.pointSizeF() if font.pointSizeF() > 0 else font.pixelSize() * 72.0 / painter.device().logicalDpiY()
    font.setPointSizeF(max(INSPECTOR_MIN_FONT_PT, points, HEADER_FONT_SIZE * 72.0 / painter.device().logicalDpiY()))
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
