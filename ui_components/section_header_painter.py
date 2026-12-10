"""Paint the common inspector disclosure header without native title glyphs."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPolygonF

from constants import (
    C_TEXT_BLUE, COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT,
    COLLAPSIBLE_GROUP_TITLE_TEXT_COLOR,
)
from .section_header_constants import (
    COMPACT_CARD_BACKGROUND, COMPACT_CARD_BORDER, COMPACT_CARD_INSET, COMPACT_CARD_RADIUS,
    COMPACT_HEADER_BACKGROUND, COMPACT_HEADER_HEIGHT, COMPACT_HEADER_TEXT,
    HEADER_ARROW_CENTER, HEADER_ARROW_HALF_SIZE, HEADER_BORDER_INSET,
    HEADER_END_INSET, HEADER_FONT_SIZE, HEADER_PEN_WIDTH, HEADER_RADIUS,
    HEADER_TEXT_INSET,
)
from .inspector_typography import INSPECTOR_MIN_FONT_PT


def paint_section_header(group, title: str, hovered: bool, *, show_arrow: bool = True, compact: bool = False,
                         header_background: str | None = None) -> None:
    """Draw a stable header with disclosure, elided text, and keyboard focus."""
    painter = QPainter(group)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, group.width(), COLLAPSIBLE_GROUP_TITLE_CLICK_HEIGHT)
    radius = HEADER_RADIUS
    border = "#A6B8CA"
    if compact:
        _paint_frame(painter, QRectF(group.rect()), COMPACT_CARD_BORDER, COMPACT_CARD_BACKGROUND, COMPACT_CARD_RADIUS)
        inset = COMPACT_CARD_INSET
        rect = QRectF(inset, inset, group.width() - 2 * inset, COMPACT_HEADER_HEIGHT)
        radius = COMPACT_CARD_RADIUS
        border = COMPACT_CARD_BORDER
    border = C_TEXT_BLUE if group.hasFocus() else "#3978BE" if hovered else border
    background = "#DCEEFF" if hovered else (header_background or COMPACT_HEADER_BACKGROUND)
    _paint_frame(painter, rect, border, background, radius)
    _paint_label(painter, rect, title, group, compact, show_arrow)
    if show_arrow:
        _paint_arrow(painter, rect, group, compact)
    painter.end()


def _paint_frame(painter, rect, border, background, radius):
    painter.setPen(QPen(QColor(border), HEADER_BORDER_INSET))
    painter.setBrush(QColor(background))
    inset = HEADER_BORDER_INSET / 2
    painter.drawRoundedRect(rect.adjusted(inset, inset, -inset, -inset), radius, radius)


def _paint_label(painter, rect, title, group, compact, show_arrow):
    font = painter.font()
    points = font.pointSizeF() if font.pointSizeF() > 0 else font.pixelSize() * 72.0 / painter.device().logicalDpiY()
    font.setPointSizeF(max(INSPECTOR_MIN_FONT_PT, points, HEADER_FONT_SIZE * 72.0 / painter.device().logicalDpiY()))
    font.setWeight(QFont.Weight.Normal if compact else QFont.Weight.DemiBold)
    painter.setFont(font)
    color = COMPACT_HEADER_TEXT if compact else COLLAPSIBLE_GROUP_TITLE_TEXT_COLOR
    painter.setPen(_enabled_color(group, color))
    start = HEADER_END_INSET if compact else HEADER_TEXT_INSET
    end = HEADER_TEXT_INSET if compact and show_arrow else HEADER_END_INSET
    text_rect = rect.adjusted(start, 0, -end, 0)
    text = painter.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, int(text_rect.width()))
    painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


def _paint_arrow(painter, rect, group, compact):
    x = rect.right() - HEADER_ARROW_CENTER if compact else HEADER_ARROW_CENTER
    y, size = rect.center().y(), HEADER_ARROW_HALF_SIZE
    points = ((x-size, y-size/2), (x, y+size/2), (x+size, y-size/2)) if group.isChecked() else (
        (x-size/2, y-size), (x+size/2, y), (x-size/2, y+size))
    pen = QPen(_enabled_color(group, C_TEXT_BLUE), HEADER_PEN_WIDTH)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(QPolygonF([QPointF(*point) for point in points]))


def _enabled_color(group, color):
    if group.isEnabled():
        return QColor(color)
    return group.palette().color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText)
