"""The disc, drawn to the proportions of a real CD-R seen from its recording side.

Music is written from the centre outwards and leaves a darker band. Each song's band here has the
place and width that it will have on the plastic. Orange is the laser working now; blue is what is
already burned and cool.
"""

from itertools import pairwise

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from .disc import CAPACITY, EDGE, FIRST, HOLE, HUB, LAST, MIRROR, radius_at
from .theme import font, look, motion_allowed

# Light falls on a disc in opposite pairs of streaks, so each list is used twice per turn.
BLANK = ["#C3D0D9", "#DDE6EA", "#B2C3D0", "#C9D6DC", "#F4F8F9", "#BCCBD6", "#C3D0D9"]
BURNT = ["#24457F", "#3A63A6", "#1B3566", "#2C5390", "#7FA6D6", "#213F78", "#24457F"]
STOPS = [0.0, 0.16, 0.3, 0.52, 0.66, 0.82, 1.0]
SILVER = ["#D3D9DD", "#F5F7F8", "#BCC5CB", "#DCE1E4", "#FFFFFF", "#C6CED3", "#D3D9DD"]
HOT, WHITE_HOT = "#FF7A1A", "#FFF1DC"
COOLS_IN = 4.5  # millimetres behind the laser
ROOM = 3.0  # pixels that the line between two songs needs on each side to have its whole strength
TINTS = [(0.60, "#E7A9B8"), (0.63, "#EBD9A0"), (0.69, "#A9DCC0"), (0.72, "#A8C6EE")]


def curve(x1: float, y1: float, x2: float, y2: float) -> QEasingCurve:
    made = QEasingCurve(QEasingCurve.Type.BezierSpline)
    made.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1, 1))
    return made


def ring(inner: float, outer: float, scale: float) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.OddEvenFill)
    for radius in (outer, inner):
        path.addEllipse(QPointF(0, 0), radius * scale, radius * scale)
    return path


def sheen(colors: list[str], angle: float = 18) -> QConicalGradient:
    gradient = QConicalGradient(QPointF(0, 0), angle)
    for half in (0.0, 0.5):
        for stop, color in zip(STOPS, colors, strict=True):
            gradient.setColorAt(min(1.0, half + stop / 2), QColor(color))
    return gradient


def rainbow(strength: int) -> QConicalGradient:
    gradient = QConicalGradient(QPointF(0, 0), 18)
    gradient.setColorAt(0, QColor(255, 255, 255, 0))
    for half in (0.0, 0.5):
        for stop, name in [(0.55, None), *TINTS, (0.77, None)]:
            color = QColor(name or "#FFFFFF")
            color.setAlpha(strength if name else 0)
            gradient.setColorAt(half + stop / 2, color)
    gradient.setColorAt(1, QColor(255, 255, 255, 0))
    return gradient


class DiscView(QWidget):
    """Fills its parent and draws the disc at `place`: centre x, centre y, diameter."""

    moving = Signal(float)  # 0 to 1 while the disc changes place

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.place = (0.0, 0.0, 100.0)
        self.bounds: list[float] = []
        self.highlight: int | None = None
        self.burnt = 0.0  # seconds of music shown as burned
        self.song: int | None = None  # the one being written
        self.heat = 0.0  # of the edge being written, from 0 to 1
        self.inviting = False
        self.verifying = self.checked = False
        self.present = True  # whether the burner holds the disc
        self.label = ""
        self._art: tuple[tuple, QPixmap, QPixmap] | None = None
        self._turned = 0.0
        self._move = QVariantAnimation(self, duration=420)
        self._move.setEasingCurve(curve(0.77, 0, 0.175, 1))
        self._move.setStartValue(0.0)
        self._move.setEndValue(1.0)
        self._move.valueChanged.connect(self._slide)
        self._route = (self.place, self.place)
        # The light looks the same after half a turn, so the disc ends as it began.
        self._turn = QVariantAnimation(self, duration=1600)
        self._turn.setEasingCurve(curve(0.23, 1, 0.32, 1))
        self._turn.setStartValue(0.0)
        self._turn.setEndValue(180.0)
        self._turn.valueChanged.connect(self._rotate)

    def catch_light(self) -> None:
        if motion_allowed():
            self._turn.start()

    def _rotate(self, degrees: float) -> None:
        self._turned = degrees
        self.update()

    def put(self, place: tuple[float, float, float], animate: bool) -> None:
        if place == self._route[1]:
            return
        self._move.stop()
        self._route = (self.place, place)
        if animate and motion_allowed() and self.isVisible():
            self._move.start()
        else:
            self._slide(1.0)

    def settle(self) -> None:
        for motion in (self._move, self._turn):
            motion.stop()
        self._turned = 0.0
        self._slide(1.0)

    def _slide(self, t: float) -> None:
        start, end = self._route
        self.place = tuple(a + (b - a) * t for a, b in zip(start, end, strict=True))
        self.moving.emit(t)
        self.update()

    def _pictures(self) -> tuple[QPixmap, QPixmap]:
        # Drawn once at the largest size of the current route, then scaled while it moves.
        size = round(max(self._route[0][2], self._route[1][2]))
        key = (size, self.devicePixelRatioF())
        if not self._art or self._art[0] != key:
            self._art = (key, self._draw(False, *key), self._draw(True, *key))
        return self._art[1], self._art[2]

    @staticmethod
    def _draw(burnt: bool, size: int, ratio: float) -> QPixmap:
        pixmap = QPixmap(round(size * ratio), round(size * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        scale = size / 2 / EDGE
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(size / 2, size / 2)
        painter.setPen(Qt.PenStyle.NoPen)
        if burnt:
            painter.fillPath(ring(MIRROR, LAST + 0.6, scale), sheen(BURNT))
            painter.fillPath(ring(MIRROR, LAST + 0.6, scale), rainbow(70))
        else:
            painter.fillPath(ring(HUB, EDGE - 0.1, scale), QColor("#EEF2F4"))
            painter.fillPath(ring(FIRST, LAST + 0.6, scale), sheen(BLANK))
            painter.fillPath(ring(FIRST, LAST + 0.6, scale), rainbow(120))
            painter.fillPath(ring(HUB, FIRST, scale), sheen(SILVER, 40))
            DiscView._plastic(painter, scale)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            lines = [
                (EDGE - 0.1, "#9DABB5", 1.0),
                (LAST + 0.6, "#FFFFFF", 1.2),
                (FIRST, "#74858F", 1.4),  # the music begins here
                (HUB, "#93A1AB", 1.0),
            ]
            for radius, color, width in lines:
                painter.setPen(QPen(QColor(color), width))
                painter.drawEllipse(QPointF(0, 0), radius * scale, radius * scale)
        painter.end()
        return pixmap

    def paintEvent(self, _event) -> None:
        x, y, size = self.place
        scale = size / 2 / EDGE
        box = QRectF(-size / 2, -size / 2, size, size)
        blank, burnt = self._pictures()
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        painter.translate(x, y)
        if not look().contrast:
            self._shadow(painter, size)
        painter.save()
        painter.rotate(self._turned)
        painter.drawPixmap(box, blank, QRectF(blank.rect()))
        edge = radius_at(min(self.burnt, CAPACITY))
        if self.burnt > 0:
            painter.setClipPath(ring(FIRST, edge, scale))
            painter.drawPixmap(box, burnt, QRectF(burnt.rect()))
        painter.restore()
        self._tracks(painter, scale)
        if self.heat:
            self._laser(painter, edge, scale)
        if self.verifying:  # the disc keeps its list of songs just inside the first one
            middle, width = (FIRST - 1.5) * scale, 2 * scale
            self._circle(painter, middle, QColor(255, 255, 255, 90), width + 8)
            self._circle(painter, middle, QColor(255, 255, 255, 230), width)
        if not self.present:
            veil = QColor(look().paper)
            veil.setAlpha(150)
            painter.fillPath(ring(HOLE, EDGE, scale), veil)
        if self.inviting:
            self._circle(painter, (EDGE + 2.5) * scale, QColor(look().accent), 3)
        if self.label:
            painter.setPen(QColor(look().ink))
            painter.setFont(font(max(11, round(size / 15)), QFont.Weight.DemiBold))
            hub = HUB * scale
            # The number is wider than the hole, so the plastic clears around it.
            mist = QRadialGradient(QPointF(0, 0), 14 * scale)
            for stop, strength in ((0.0, 255), (0.68, 255), (1.0, 0)):
                color = QColor(look().paper)
                color.setAlpha(strength)
                mist.setColorAt(stop, color)
            painter.fillPath(ring(0, 14, scale), mist)
            painter.drawText(
                QRectF(-hub, -hub, 2 * hub, 2 * hub), Qt.AlignmentFlag.AlignCenter, self.label
            )

    @staticmethod
    def _plastic(painter: QPainter, scale: float) -> None:
        """The clear centre, where nothing can be burned: the page shows through it."""
        body = QRadialGradient(QPointF(0, 0), HUB * scale)
        for stop, shade in ((0.42, 34), (0.5, 12), (0.8, 8), (1.0, 46)):
            body.setColorAt(stop, QColor(70, 92, 112, shade))
        painter.fillPath(ring(HOLE, HUB, scale), body)
        light = QConicalGradient(QPointF(0, 0), 40)
        for half in (0.0, 0.5):
            for stop, strength in ((0.0, 0), (0.06, 190), (0.12, 0), (0.5, 0)):
                light.setColorAt(half + stop, QColor(255, 255, 255, strength))
        painter.fillPath(ring(HOLE, HUB, scale), light)
        for radius, shade in ((16.4, 60), (HOLE, 110)):  # the ridge for stacking, and the hole
            painter.setPen(QPen(QColor(70, 92, 112, shade), 1))
            painter.drawEllipse(QPointF(0, 0), radius * scale, radius * scale)
            painter.setPen(QPen(QColor(255, 255, 255, 200), 1.2))
            painter.drawEllipse(QPointF(0, 0), radius * scale + 1.2, radius * scale + 1.2)
        painter.setPen(Qt.PenStyle.NoPen)

    def _laser(self, painter: QPainter, edge: float, scale: float) -> None:
        """Hot where the light touches, and cooling into blue just behind it."""
        outer = edge + 1.6
        glow = QRadialGradient(QPointF(0, 0), outer * scale)
        for away, strength in ((-COOLS_IN, 0), (-2.2, 70), (-0.7, 235), (0.4, 235), (1.6, 0)):
            color = QColor(HOT)
            color.setAlpha(round(strength * self.heat))
            glow.setColorAt((edge + away) / outer, color)
        painter.fillPath(ring(max(FIRST, edge - COOLS_IN), outer, scale), glow)
        line = QColor(WHITE_HOT)
        line.setAlphaF(self.heat)
        self._circle(painter, edge * scale, line, 1.6)

    def _shadow(self, painter: QPainter, size: float) -> None:
        drop, scale = size * 0.035, size / 2 / EDGE
        radius = size * 0.56
        shade = QRadialGradient(QPointF(0, drop), radius)
        shade.setColorAt(0.80, QColor(28, 40, 54, 70))
        shade.setColorAt(0.89, QColor(28, 40, 54, 30))
        shade.setColorAt(1.0, QColor(28, 40, 54, 0))
        painter.fillPath(ring(EDGE - 1, EDGE * 1.2, scale), shade)

    def _tracks(self, painter: QPainter, scale: float) -> None:
        if len(self.bounds) < 2:
            return
        # The music has a place of its own. What stays silver at the outside stays free.
        end = radius_at(min(self.bounds[-1], CAPACITY))
        begin = radius_at(min(self.burnt, CAPACITY))
        if end > begin:
            painter.fillPath(ring(begin, end, scale), QColor(31, 75, 153, 34))
        self._circle(painter, end * scale, QColor(40, 66, 96, 170), 1.6)
        places = [radius_at(min(seconds, CAPACITY)) * scale for seconds in self.bounds]
        # The lines of very short songs would merge into a ring that looks burned. With this, the
        # closer they are the lighter they get, and many together are as light as a few apart.
        free = [ROOM, *(min(after - before, ROOM) for before, after in pairwise(places))]
        for song, seconds in enumerate(self.bounds[:-1]):
            if seconds <= CAPACITY:
                done = self.burnt > 0 and seconds <= self.burnt
                light = QColor(255, 255, 255, 190 if self.checked else 60)
                color = light if done else QColor(40, 66, 96, 95)
                strength = (free[song] + free[song + 1]) / (2 * ROOM)
                if strength == 1:
                    self._circle(painter, places[song], color, 1)
                else:  # filled, because the joints of so many strokes would add up and show
                    color.setAlphaF(color.alphaF() * strength)
                    painter.fillPath(ring(places[song] - 0.5, places[song] + 0.5, 1), color)
        for song, strength, done in ((self.highlight, 150, 0.0), (self.song, 46, self.burnt)):
            if song is not None and song + 1 < len(self.bounds):
                start, end = (min(s, CAPACITY) for s in self.bounds[song : song + 2])
                start = max(start, done)
                if end > start:
                    band = QColor(look().accent)
                    band.setAlpha(strength)
                    painter.fillPath(ring(radius_at(start), radius_at(end), scale), band)
        excess = self.bounds[-1] - CAPACITY
        if excess > 0:
            # What does not fit hangs over the edge, as wide as it would be on a larger disc.
            width = max(5.0, (radius_at(CAPACITY + excess) - LAST) * scale)
            self._circle(painter, EDGE * scale + 3 + width / 2, QColor(look().warn), width)

    @staticmethod
    def _circle(painter: QPainter, radius: float, color: QColor, width: float) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(color, width))
        painter.drawEllipse(QPointF(0, 0), radius, radius)
