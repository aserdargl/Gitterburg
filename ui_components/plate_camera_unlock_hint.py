"""Point to the camera lock when a view button is pressed."""

from PySide6.QtCore import QEasingCurve, QPointF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel

from constants import C_TEXT_BLUE


class PlateCameraUnlockHint(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("PlateCameraUnlockHint")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setContentsMargins(36, 0, 0, 0)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(520)
        self.animation.setLoopCount(5)
        self.animation.setStartValue(10.0)
        self.animation.setKeyValueAt(0.5, 0.0)
        self.animation.setEndValue(10.0)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.animation.valueChanged.connect(lambda _value: self.update())

    def minimumSizeHint(self):
        return QSize(36, super().minimumSizeHint().height())

    def play(self, text):
        self.setText(text)
        self.setAccessibleName(text)
        self.animation.stop()
        self.animation.start()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(C_TEXT_BLUE), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        x = 4 + float(self.animation.currentValue())
        y = self.height() / 2
        tip = QPointF(x, y)
        painter.drawLine(tip, QPointF(x + 16, y))
        painter.drawLine(tip, QPointF(x + 6, y - 5))
        painter.drawLine(tip, QPointF(x + 6, y + 5))
