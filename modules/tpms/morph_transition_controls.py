"""Live interval hints and full-specimen transition controls."""

import math

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel


def connect_transition_controls(app, form, field_key):
    """Keep custom intervals unrestricted and full-specimen intervals in sync."""
    start, end = app.inputs["morph_start"], app.inputs["morph_end"]
    extent = app.inputs["morph_extent"]
    axis = app.inputs["morph_axis"]
    blend_mode = app.inputs["morph_blend_mode"]
    hints = {}
    tooltip = ("Distances are measured from the specimen minimum along the selected axis, "
               "independent of the export Z range. Negative positions and positions beyond "
               "the specimen are allowed. Start must be less than End.")
    for name, widget in (("start", start), ("end", end)):
        label = QLabel()
        label.setObjectName(f"morph_{name}_limits")
        font = label.font()
        font.setPointSizeF(7.5)
        font.setWeight(QFont.Weight.Light)
        label.setFont(font)
        label.setToolTip(tooltip)
        row = app.input_meta[f"morph_{name}"]["row"].layout()
        row.insertWidget(row.count() - 1, label)
        widget.setToolTip(tooltip)
        hints[name] = label
    span = QLabel()
    span.setObjectName("morph_transition_span")
    span.setWordWrap(True)
    span.setToolTip(tooltip)
    form.addWidget(span)

    def number(widget):
        try:
            value = float(widget.text())
            return value if math.isfinite(value) else None
        except ValueError:
            return None

    def update(*_args, sync=True):
        fixed = blend_mode.currentIndex() == 1
        for key in ("morph_axis", "morph_extent", "morph_start", "morph_end"):
            app.input_meta[key]["row"].setVisible(not fixed)
        app.input_meta["morph_blend_ratio"]["row"].setVisible(fixed)
        app.findChild(QLabel, "morph_blend_summary").setVisible(fixed)
        span.setVisible(not fixed)
        selected = axis.currentText()
        length = number(app.inputs[field_key({"X": "length", "Y": "width", "Z": "height"}[selected])])
        if sync and not fixed and extent.currentIndex() == 1 and length is not None and length > 0:
            if start.text() != "0":
                start.setText("0")
            if number(end) != length:
                end.setText(f"{length:.15g}")
        a, b = number(start), number(end)
        hints["start"].setText(f"min: -inf | max: < {b:g}" if b is not None else "min: -inf | max: < End")
        hints["end"].setText(f"min: > {a:g} | max: +inf" if a is not None else "min: > Start | max: +inf")
        bounds = f"{selected} specimen: 0 to {length:g} mm (local)." if length is not None else "Enter a valid specimen size."
        if a is None or b is None:
            bounds += " Enter finite Start and End values."
        elif a >= b:
            bounds += " Start must be less than End."
        span.setText(bounds)

    for widget in (start, end):
        widget.textChanged.connect(lambda *_args: update(sync=False))
        widget.textEdited.connect(lambda: extent.setCurrentIndex(0))
    blend_mode.currentIndexChanged.connect(update)
    extent.currentIndexChanged.connect(update)
    axis.currentTextChanged.connect(update)
    for key in ("length", "width", "height"):
        app.inputs[field_key(key)].textChanged.connect(update)
    update()
