"""Selected-layer and cumulative 3D toolpaths in the shared preview panel."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStackedLayout, QVBoxLayout, QWidget

from constants import C_TEXT_BLUE
from services.fdm_toolpath_preview import ToolpathPreview
from styles import compact_slider_stylesheet
from ui_components.command_bar_constants import COMMAND_SWITCH
from ui_components.command_button import configure_command_button
from ui_components.custom_widgets import _NoScrollSlider
from ui_components.fdm_toolpath_stack import PATH_COLORS, ToolpathCanvas, ToolpathStackCanvas

_PLOT_MARGIN = 22


class FdmLayerPreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FdmLayerPreview")
        self.data = None
        self.cumulative_roles = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        self.filename = QLabel()
        self.filename.setTextFormat(Qt.TextFormat.PlainText)
        self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addWidget(self.filename, 1)
        self.legend = {}
        for role, color in PATH_COLORS.items():
            label = QLabel(f'<span style="color: {color};">&#9632;</span> {role}')
            header.addWidget(label)
            self.legend[role] = label
        self.view_3d = QPushButton("3D")
        self.view_3d.setObjectName("FdmToolpaths3D")
        self.view_3d.setAccessibleName("Cumulative 3D toolpaths")
        self.view_3d.setToolTip("Show all print paths up to the selected layer. Toggle off for the top view.")
        self.view_3d.setCheckable(True)
        configure_command_button(self.view_3d, width=48, role=COMMAND_SWITCH, bottom=True)
        header.addWidget(self.view_3d)
        layout.addLayout(header)

        self.canvas = _ToolpathCanvas()
        self.stack_canvas = ToolpathStackCanvas()
        self.views = QStackedLayout()
        self.views.addWidget(self.canvas)
        self.views.addWidget(self.stack_canvas)
        self.view_3d.toggled.connect(self._switch_view)
        layout.addLayout(self.views, 1)

        navigation = QHBoxLayout()
        label = QLabel("Layer")
        navigation.addWidget(label)
        self.slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("FdmLayerSlider")
        self.slider.setAccessibleName("Print layer")
        self.slider.setStyleSheet(compact_slider_stylesheet())
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self._show_layer)
        label.setBuddy(self.slider)
        navigation.addWidget(self.slider, 1)
        self.position = QLabel()
        self.position.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        navigation.addWidget(self.position)
        layout.addLayout(navigation)

    def set_output(self, path: Path, data: ToolpathPreview) -> None:
        self.data = data
        self.cumulative_roles = []
        roles = frozenset()
        for layer in data.layers:
            roles = roles.union(layer.paths)
            self.cumulative_roles.append(roles)
        self.filename.setText(path.name)
        self.filename.setToolTip(str(path))
        self.canvas.bounds = data.bounds
        self.canvas.data = data
        self.stack_canvas.set_output(data)
        count = len(data.layers)
        largest_z = max(abs(layer.height) for layer in data.layers)
        count_width = "8" * len(str(count))
        z_width = "8" * len(str(int(largest_z)))
        self.position.setMinimumWidth(self.position.fontMetrics().horizontalAdvance(
            f"{count_width} / {count_width}     Z -{z_width}.8888 mm"
        ))
        self.slider.setRange(1, count)
        self.slider.setValue(1)
        self.slider.setEnabled(count > 1)
        self._show_layer(1)

    def clear(self) -> None:
        self.data = None
        self.cumulative_roles.clear()
        self.slider.setEnabled(False)
        self.canvas.data = None
        self.canvas.set_layer(0)
        self.stack_canvas.set_output(None)

    def _switch_view(self, enabled: bool) -> None:
        self.views.setCurrentWidget(self.stack_canvas if enabled else self.canvas)
        self._show_layer(self.slider.value())

    def _show_layer(self, index: int) -> None:
        if self.data is None:
            return
        layer = self.data.layers[index - 1]
        height = f"{layer.height:.4f}".rstrip("0").rstrip(".")
        self.position.setText(f"{index} / {len(self.data.layers)}     Z {height} mm")
        self.slider.setAccessibleDescription(self.position.text())
        roles = self.cumulative_roles[index - 1] if self.view_3d.isChecked() else layer.paths
        for role, label in self.legend.items():
            label.setVisible(role in roles)
        self.canvas.set_layer(index - 1)
        self.stack_canvas.set_layer(index - 1)


class _ToolpathCanvas(ToolpathCanvas):
    def __init__(self):
        super().__init__()
        self.setAccessibleName("Selected layer toolpaths, top view")
        self.bounds = (0.0, 0.0, 0.0, 0.0)

    def set_layer(self, index: int) -> None:
        self.visible_layer = index
        self.update()

    @property
    def layer(self):
        return None if self.data is None else self.data.layers[self.visible_layer]

    def _scale(self):
        x0, y0, x1, y1 = self.bounds
        width, height = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        scale = min((self.width() - 2 * _PLOT_MARGIN) / width, (self.height() - 2 * _PLOT_MARGIN) / height)
        return scale, min(width, height)

    def _web_camera(self):
        if min(self.width(), self.height()) <= 2 * _PLOT_MARGIN:
            return None
        scale, span = self._scale()
        x0, y0, x1, y1 = self.bounds
        z = self.layer.height
        length = next((value for value in (100, 50, 20, 10, 5, 2, 1, 0.5) if value <= span / 4), 0.25)
        return {"focus": [(x0 + x1) / 2, (y0 + y1) / 2, z], "toward": [0, 0, 1], "up": [0, 1, 0],
                "scale": scale, "distance": 10, "toolpaths": {"layer": self.visible_layer, "cumulative": False,
                "scaleBar": [length, _PLOT_MARGIN, C_TEXT_BLUE]}}
