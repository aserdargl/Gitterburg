from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QApplication, QGraphicsEllipseItem, QGraphicsItem, QGraphicsRectItem, QGraphicsSimpleTextItem


class RegionOpacityCloser(QObject):
    """Close a paired panel when clicking outside the target and button."""

    def __init__(self, button: object, panel: object):
        super().__init__(panel)
        self.button = button
        self.panel = panel

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.MouseButtonPress or not self.panel.isVisible():
            return False
        widget = QApplication.widgetAt(event.globalPosition().toPoint())
        current = widget
        while current is not None:
            if current in {self.panel, self.button}:
                return False
            current = current.parentWidget()
        self.panel.hide()
        self.button.show()
        self.button.setChecked(False)
        return False


class RegionContactNode(QGraphicsEllipseItem):
    """Editable node representing one region in the merge graph."""

    def __init__(
        self,
        builder,
        index: int,
        name: str,
        color: str,
        transparent: bool = False,
        hidden: bool = False,
        invisibility: int = 0,
    ):
        super().__init__(0, 0, 45, 45)
        self.builder = builder
        self.region_index = index
        self.region_name = name
        self._drag_start_pos = QPointF(0, 0)
        self.setBrush(QBrush(QColor(color)))
        self.setPen(QPen(QColor("#203040"), 1.4))
        if invisibility <= 0:
            invisibility = 100 if hidden else (70 if transparent else 0)
        self.setOpacity(max(0.0, min(1.0, (100.0 - float(invisibility)) / 100.0)))
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges,
        )
        label = QGraphicsSimpleTextItem(name, self)
        label.setBrush(QBrush(QColor("#FFFFFF")))
        bounds = label.boundingRect()
        label.setPos((45 - bounds.width()) * 0.5, (45 - bounds.height()) * 0.5 - 1)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.builder._region_contact_graph_update_edges()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self._drag_start_pos = QPointF(self.pos())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.builder._region_contact_node_released(self, QPointF(self._drag_start_pos))


class RegionMergeLabel(QGraphicsRectItem):
    """Drag/ click target for editable transition labels on region graph."""

    def __init__(self, builder, index: int):
        super().__init__(0, 0, 36, 22)
        self.builder = builder
        self.merge_index = index
        self._press_scene_pos = QPointF(0, 0)
        self._press_item_pos = QPointF(0, 0)
        self._dragged = False
        self._updating_position = False
        self.setBrush(QBrush(QColor("#1F4F82")))
        self.setPen(QPen(QColor("#17385C"), 1.0))
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges,
        )
        text = QGraphicsSimpleTextItem(f"M{index + 1}", self)
        text.setBrush(QBrush(QColor("#FFFFFF")))
        text.setPos(8, 3)

    def itemChange(self, change, value):
        if (
            change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged
            and not self._updating_position
        ):
            self.builder._region_contact_label_moved(self.merge_index, QPointF(self.pos()))
            self.builder._region_contact_graph_update_edges()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self._press_scene_pos = QPointF(event.scenePos())
        self._press_item_pos = QPointF(self.pos())
        self._dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        delta = event.scenePos() - self._press_scene_pos
        if abs(delta.x()) > 3 or abs(delta.y()) > 3:
            self._dragged = True
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if not self._dragged:
            self.setPos(self._press_item_pos)
            self.builder._region_studio_open_merge_dialog(self.merge_index)
            event.accept()
