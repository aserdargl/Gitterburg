"""Transient, mouse-transparent guidance for invalid settings."""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygon
from PySide6.QtWidgets import QWidget

from constants import C_BTN_RED


class SettingArrows(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.hide()
        self.fields = ()
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.tick)

    def start(self, fields):
        self.fields = tuple(fields)
        self.remaining = None
        self.bright = False
        self.tick()
        self.timer.start()

    def finish(self):
        # Leave the controls marked briefly for manual editing after dismissal.
        self.remaining = 12

    def stop(self):
        self.timer.stop()
        self.fields = ()
        self.hide()

    def tick(self):
        if self.remaining == 0 or not self.fields:
            self.stop()
            return
        if self.remaining is not None:
            self.remaining -= 1
        self.bright = not self.bright
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setOpacity(1 if self.bright else .22)
        color = QColor(C_BTN_RED)
        tint = QColor(color)
        tint.setAlpha(65)
        for field in self.fields:
            if not field.isVisible() or field.visibleRegion().isEmpty():
                continue
            rect = QRect(field.mapTo(self.parentWidget(), QPoint()), field.size())
            painter.setPen(QPen(color, 3))
            painter.setBrush(tint)
            painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 5, 5)
            painter.save()
            left = rect.left() > 78
            painter.translate(rect.left()-4 if left else rect.right()+4, rect.center().y())
            painter.scale(1 if left else -1, 1)
            painter.setPen(QPen(Qt.white, 2))
            painter.setBrush(color)
            painter.drawPolygon(QPolygon([QPoint(x, y) for x, y in (
                (0, 0), (-25, -15), (-25, -6), (-68, -6),
                (-68, 6), (-25, 6), (-25, 15))]))
            painter.restore()
        painter.end()
