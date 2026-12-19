"""Two ordinary controls that stay visible with any colours and any size of text."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QComboBox

from .theme import look, scaled


class Choice(QComboBox):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if look().contrast:  # Qt draws the edge with a shade of the background
            painter = QPainter(self)
            painter.setPen(QPen(QColor(look().accent if self.hasFocus() else look().ink), 2))
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))


class Check(QCheckBox):
    def sizeHint(self) -> QSize:
        text = self.fontMetrics().size(0, self.text())
        return QSize(text.width() + scaled(20) + 16, max(text.height(), scaled(20)) + 8)

    def hitButton(self, _position) -> bool:
        return True

    def paintEvent(self, _event) -> None:
        now, side = look(), scaled(18)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(2, (self.height() - side) / 2, side, side)
        on = self.isChecked()
        painter.setBrush(QColor(now.ink if on else now.field))
        painter.setPen(QPen(QColor(now.accent if self.hasFocus() else now.quiet), 2))
        painter.drawRoundedRect(box, 4, 4)
        if on:
            pen = QPen(QColor(now.on_ink), side / 8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            points = ((0.25, 0.52), (0.43, 0.70), (0.76, 0.32))
            painter.drawPolyline([box.topLeft() + QPointF(x * side, y * side) for x, y in points])
        painter.setPen(QColor(now.ink if self.isEnabled() else now.quiet))
        words = self.rect().adjusted(side + 12, 0, 0, 0)
        painter.drawText(words, Qt.AlignmentFlag.AlignVCenter, self.text())
