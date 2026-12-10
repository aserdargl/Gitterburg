"""Draggable object library rows with a compact build plate action."""

from PySide6.QtCore import QMimeData, QSize, Qt
from PySide6.QtWidgets import QHeaderView, QPushButton, QTreeWidgetItem

from ui_components.command_button import configure_command_button
from ui_components.icon_button_constants import IconName
from ui_components.icon_catalog import load_icon
from ui_components.inspector_control_heights import KEEP_CONTROL_HEIGHT
from ui_components.inspector_typography import enforce_inspector_font
from ui_components.printing_section_resize import PrintingSectionTree


PRINTING_OBJECT_MIME = "application/x-gitterburg-printing-object"
_ID_ROLE = Qt.ItemDataRole.UserRole


def printing_object_drag_id(event):
    if not isinstance(event.source(), PrintingObjectsList):
        return None
    data = event.mimeData()
    if not data.hasFormat(PRINTING_OBJECT_MIME):
        return None
    return bytes(data.data(PRINTING_OBJECT_MIME)).decode("utf-8")


class PrintingObjectsList(PrintingSectionTree):
    def __init__(self, parent, add_object):
        super().__init__(parent)
        self.add_object = add_object
        self.setColumnCount(2)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setDragDropMode(self.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.header().setStretchLastSection(False)
        self.header().setMinimumSectionSize(0)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.set_preferred_height(120)
        enforce_inspector_font(self)

    def set_language(self, language):
        self.setAccessibleName("Nesneler" if language == "TR" else "Objects")
        self._add_label = "Tablaya ekle" if language == "TR" else "Add to plate"
        for row in range(self.topLevelItemCount()):
            self._label_action(self.topLevelItem(row))

    def set_entries(self, entries):
        current = self.currentItem()
        selected_id = current.data(0, _ID_ROLE) if current is not None else None
        self.clear()
        size = self.fontMetrics().height()
        self.setColumnWidth(1, size)
        for identifier, name in entries:
            item = QTreeWidgetItem(self, [name])
            item.setData(0, _ID_ROLE, identifier)
            item.setToolTip(0, name)
            button = QPushButton()
            button.setObjectName("printingObjectAddButton")
            button.setProperty("commandFixedSlot", True)
            button.setProperty(KEEP_CONTROL_HEIGHT, True)
            button.setIcon(load_icon(IconName.OBJECTS))
            button.setIconSize(QSize(size - 2, size - 2))
            configure_command_button(button, width=size, height=size)
            button.clicked.connect(lambda _checked=False, key=identifier: self.add_object(key))
            self.setItemWidget(item, 1, button)
            self._label_action(item)
            if identifier == selected_id:
                self.setCurrentItem(item)

    def rename_entry(self, identifier, name):
        for row in range(self.topLevelItemCount()):
            item = self.topLevelItem(row)
            if item.data(0, _ID_ROLE) == identifier:
                item.setText(0, name)
                item.setToolTip(0, name)
                self._label_action(item)
                return

    def _label_action(self, item):
        button = self.itemWidget(item, 1)
        label = f"{self._add_label}: {item.text(0)}"
        button.setAccessibleName(label)
        button.setToolTip(label)

    def mimeTypes(self):
        return [PRINTING_OBJECT_MIME]

    def mimeData(self, items):
        mime = QMimeData()
        if items:
            identifier = items[0].data(0, _ID_ROLE)
            mime.setData(PRINTING_OBJECT_MIME, identifier.encode("utf-8"))
        return mime
