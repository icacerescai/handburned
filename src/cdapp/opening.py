"""What is seen while the program loads: the laser writes the logo, and the window takes its place.

There is only one window, and it opens at once with nothing in it but paper. The rest of the program
is read behind the drawing. The logo lies where the blank disc of the first screen will be.
"""

import re
import sys
import threading
from bisect import bisect_right
from collections.abc import Callable
from functools import cache
from itertools import pairwise

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from . import drawing
from .brand import NAME
from .theme import fit, look, motion_allowed, scaled

SIZE = (1040, 720)  # of the window, before the size of the text
STRIP = 48  # height of the dark strip of the simulated burner
WRITING = 1.1  # seconds, until the last of it has cooled
LEAVING = 0.16
FRAME = 16  # milliseconds
LONGEST_STEP = 0.05  # seconds; after a pause the laser goes on from where it was

COLD = 0.34  # seconds from the moment the laser passes until that point is blue
LIFTED = 0.8343 * drawing.SECONDS  # when the laser leaves, in seconds of the original drawing
PACE = LIFTED / (WRITING - COLD)  # it writes faster than there, and the end has time to cool
NIB = 36  # wider than the stroke, which is cut to its outline
SHADES = 40  # steps of colour from hot to cold

# Everything the laser writes loses its heat as metal does, and ends in the blue of a burned disc.
# The h and the disc have each their own blue, far enough apart to read the h at 16 pixels.
HEAT_ON_LIGHT = ((0, "#FFC46B"), (0.12, "#FB8A24"), (0.34, "#DE4E0A"), (0.56, "#A32C3A"))
HEAT_ON_DARK = ((0, "#FFF0CF"), (0.12, "#FFB45C"), (0.34, "#FF6F1A"), (0.56, "#C23F4A"))
ON_LIGHT = ("#13326B", "#4583D4")  # the h, the disc
ON_DARK = ("#C6DDFB", "#3F80D8")
VIOLET = 0.78, "#5A3A86", "#7C5BB0"  # the last colour before blue, on light and on dark
PARTED = 0.56  # from here on the h and the disc go each to its own blue
BEAM, CORE = "#FF7A1A", "#FFF6E4"


def place_of_disc(width: int, height: float) -> tuple[float, float, float]:
    """Centre and size of the disc on the first screen, as window.py puts it."""
    header, words = scaled(64), scaled(178)
    free = height - header - 34
    return width / 2, header + 4 + (free - words) / 2, max(min(free - words, 560), 0) * 0.96


def shape(outline: str) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    for command, numbers in re.findall(r"([MLQCZ])([^MLQCZ]*)", outline):
        values = [float(number) for number in re.findall(r"-?[\d.]+", numbers)]
        points = [QPointF(x, y) for x, y in zip(values[::2], values[1::2], strict=True)]
        if command == "M":
            path.moveTo(points[0])
        elif command == "L":
            path.lineTo(points[0])
        elif command == "Q":
            path.quadTo(*points)
        elif command == "C":
            for start in range(0, len(points), 3):
                path.cubicTo(*points[start : start + 3])
        else:
            path.closeSubpath()
    return path


def between(rows: list[tuple[float, ...]], moment: float) -> tuple[float, ...]:
    """The values of a moment, in a list that begins each row with its own."""
    after = min(max(bisect_right(rows, (moment, float("inf"))), 1), len(rows) - 1)
    (start, *low), (end, *high) = rows[after - 1], rows[after]
    part = min(max((moment - start) / (end - start), 0.0), 1.0)
    return tuple(a + (b - a) * part for a, b in zip(low, high, strict=True))


def mix(one: str, other: str, part: float) -> QColor:
    a, b = QColor(one), QColor(other)
    pairs = ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))
    return QColor(*(round(x + (y - x) * part) for x, y in pairs))


def cooling(stops: tuple[tuple[float, str], ...]) -> list[tuple[float, QColor]]:
    """The colours of a point as it cools, each with the age at which it begins."""
    shades = []
    for step in range(SHADES):
        at = step / SHADES
        (start, hot), (end, less) = next(pair for pair in pairwise(stops) if at < pair[1][0])
        shades.append((at * COLD * PACE, mix(hot, less, (at - start) / (end - start))))
    return shades


class Stroke:
    """One line of the hand, which the laser follows."""

    def __init__(self, points, written):
        self.points, self.written = [QPointF(*point) for point in points], written
        self.reached = [0.0]
        for one, other in pairwise(points):
            step = ((other[0] - one[0]) ** 2 + (other[1] - one[1]) ** 2) ** 0.5
            self.reached.append(self.reached[-1] + step)

    def length(self, seconds: float) -> float:
        return between(self.written, 100 * seconds / drawing.SECONDS)[0]

    def part(self, start: float, end: float) -> QPolygonF:
        first, last = bisect_right(self.reached, start), bisect_right(self.reached, end)
        return QPolygonF([self._at(start), *self.points[first:last], self._at(end)])

    def _at(self, length: float) -> QPointF:
        after = min(max(bisect_right(self.reached, length), 1), len(self.points) - 1)
        low, high = self.reached[after - 1], self.reached[after]
        part = min(max((length - low) / (high - low), 0.0), 1.0)
        return self.points[after - 1] * (1 - part) + self.points[after] * part


class Logo:
    """The logo at any moment of its drawing, in the box of 256 of the original."""

    def __init__(self, dark: bool):
        self.colors = ON_DARK if dark else ON_LIGHT
        self.h, self.disc = shape(drawing.H), shape(drawing.DISC)
        self.box = self.h.boundingRect().united(self.disc.boundingRect())
        heat = HEAT_ON_DARK if dark else HEAT_ON_LIGHT
        violet = (VIOLET[0], VIOLET[1 + dark])
        of_h, of_disc = (cooling((*heat, violet, (1, blue))) for blue in self.colors)
        parted = next(at for at, (age, _) in enumerate(of_h) if age >= PARTED * COLD * PACE)
        stem = Stroke(drawing.STEM, drawing.STEM_WRITTEN)
        line = Stroke(drawing.LINE, drawing.LINE_WRITTEN)
        down, along = shape(drawing.STEM_OUTLINE), shape(drawing.LINE_OUTLINE)
        cold = COLD * PACE
        # The nib is wide, and the disc passes close to the h: neither may leave its color there.
        meet = next(
            length
            for point, length in zip(line.points, line.reached, strict=True)
            if self.disc.contains(point)
        )
        all_of_it, to_h = (0.0, float("inf")), (0.0, meet + NIB)
        to_disc, from_disc = (meet - NIB, float("inf")), (meet + NIB, float("inf"))
        # Each with the part of the line it may paint, and the age at which another takes its place.
        self.trail = (
            (stem, down, all_of_it, of_h, cold),
            (line, along, to_h, of_h[:parted], of_h[parted][0]),
            (line, self.disc, from_disc, of_h[:parted], of_h[parted][0]),
            (line, self.h, to_h, of_h[parted:], cold),
            (line, self.disc, to_disc, of_disc[parted:], cold),
        )
        self.cooled = (
            (stem, down, all_of_it, QColor(self.colors[0])),
            (line, self.h, to_h, QColor(self.colors[0])),
            (line, self.disc, to_disc, QColor(self.colors[1])),
        )

    def paint_whole(self, painter: QPainter) -> None:
        painter.fillPath(self.disc, QColor(self.colors[1]))
        painter.fillPath(self.h, QColor(self.colors[0]))

    def paint_cooled(self, painter: QPainter, before: float, seconds: float) -> None:
        """What has cooled between two moments. It stays as it is, so it is painted only once."""
        for stroke, outline, limits, color in self.cooled:
            start, end = (stroke.length(moment - COLD * PACE) for moment in (before, seconds))
            self._write(painter, stroke, outline, limits, [(start, end, color)])

    def paint_trail(self, painter: QPainter, seconds: float) -> None:
        """What is still hot, and the laser."""
        for stroke, outline, limits, colors, until in self.trail:
            ends = [stroke.length(seconds - age) for age in (*(age for age, _ in colors), until)]
            parts = zip(ends[1:], ends, (color for _, color in colors), strict=False)
            self._write(painter, stroke, outline, limits, parts)
        self._laser(painter, seconds)

    @staticmethod
    def _write(painter: QPainter, stroke: Stroke, outline: QPainterPath, limits, parts) -> None:
        low, high = limits
        cut = [(max(start, low), min(end, high), color) for start, end, color in parts]
        cut = [part for part in cut if part[0] < part[1]]
        if not cut:
            return
        painter.save()
        painter.setClipPath(outline, Qt.ClipOperation.IntersectClip)
        for start, end, color in cut:
            # Each part begins a little under the one before, so that no gap shows.
            painter.setPen(QPen(color, NIB, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawPolyline(stroke.part(max(start - 3, 0.0), end))
        painter.restore()

    def _laser(self, painter: QPainter, seconds: float) -> None:
        begins, ends = 0.06, LIFTED
        strength, size = between(
            [(0, 0, 0.3), (begins, 1, 1.25), (begins + 0.1, 1, 1), (ends, 1, 1)]
            + [(ends + 0.06, 1, 1.3), (ends + 0.22, 0, 0.3), (drawing.SECONDS, 0, 0.3)],
            seconds,
        )
        painter.save()
        painter.translate(*between(drawing.LASER, 100 * seconds / drawing.SECONDS))
        painter.scale(size, size)
        painter.setOpacity(painter.opacity() * strength)
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QRadialGradient(QPointF(0, 0), 34)
        for stop, shade in ((0, 0.95), (0.4, 0.5), (1, 0)):
            color = QColor(BEAM)
            color.setAlphaF(shade)
            glow.setColorAt(stop, color)
        for radius, brush in ((34, glow), (10, QColor(BEAM)), (6, QColor(CORE))):
            painter.setBrush(brush)
            painter.drawEllipse(QPointF(0, 0), radius, radius)
        painter.restore()


@cache
def logo(dark: bool) -> Logo:
    return Logo(dark)


class Opening(QWidget):
    """The drawing, over the window until it is ready."""

    over = Signal()

    def __init__(self, parent: QWidget, foot: int = 0):
        super().__init__(parent)
        self.foot = foot
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAccessibleName(NAME)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.moves = motion_allowed()
        self.seconds = 0.0 if self.moves else WRITING
        self.left = 0.0  # how much of it has gone, from 0 to 1
        self._kept: tuple[tuple, float, QPixmap] | None = None  # what has cooled, and until when
        self.below = None  # a picture of the window that is under it
        self.skipped = self.ready = False
        self._clock = QElapsedTimer()
        self._beat = QTimer(self, interval=FRAME, timerType=Qt.TimerType.PreciseTimer)
        self._beat.timeout.connect(self.advance)

    @property
    def drawn(self) -> bool:
        return self.seconds >= WRITING

    def start(self) -> None:
        if not self.drawn:
            self._clock.start()
            self._beat.start()

    def advance(self) -> None:
        """One more frame, if it is time for it."""
        if not self._beat.isActive() or self._clock.elapsed() < FRAME - 2:
            return
        step = min(self._clock.restart() / 1000, LONGEST_STEP)
        if not self.drawn:
            self.seconds = min(self.seconds + step, WRITING)
        elif self.below:
            self.left = min(self.left + step / LEAVING, 1.0)
        self.repaint()
        if self.left >= 1:
            self._end()
        elif self.drawn and not self.below:
            self._beat.stop()
            self._leave()

    def let_go(self, window: QWidget) -> None:
        """The window is ready under the drawing."""
        self.ready, self._window = True, window
        self._leave()

    def skip(self) -> None:
        self.skipped, self.seconds = True, WRITING
        self.update()
        self._leave()

    def _leave(self) -> None:
        if not (self.ready and self.drawn) or self.below:
            return
        if self.skipped or not self.moves:
            self._end()
            return
        self.below = self._window.grab()
        self._clock.start()
        self._beat.start()

    def _end(self) -> None:
        self._beat.stop()
        if not self.isHidden():
            self.over.emit()  # before it hides, or Qt would give the keyboard to any button
            self.hide()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paper = QColor(look().paper)
        painter.fillRect(self.rect(), paper)
        drawn = logo(paper.lightnessF() < 0.5)
        painter.setOpacity(1 - self.left)
        if self.drawn:
            painter.setTransform(self._place(drawn), True)
            drawn.paint_whole(painter)
            painter.resetTransform()
        else:
            seconds = self.seconds * PACE
            painter.drawPixmap(0, 0, self._cooled(drawn, seconds))
            painter.setTransform(self._place(drawn), True)
            drawn.paint_trail(painter, seconds)
        if self.below:
            painter.setOpacity(self.left)
            painter.drawPixmap(0, 0, self.below)

    def _place(self, drawn: Logo) -> QTransform:
        x, y, size = place_of_disc(self.width(), self.height() - self.foot)
        scale, centre = size / drawn.box.width(), drawn.box.center()
        return (
            QTransform.fromTranslate(x, y).scale(scale, scale).translate(-centre.x(), -centre.y())
        )

    def _cooled(self, drawn: Logo, seconds: float) -> QPixmap:
        """Painting the whole logo for each picture would be too slow for a large screen."""
        key = (drawn, self.size(), self.devicePixelRatioF())
        if not self._kept or self._kept[0] != key or self._kept[1] > seconds:
            picture = QPixmap(self.size() * self.devicePixelRatioF())
            picture.setDevicePixelRatio(self.devicePixelRatioF())
            picture.fill(Qt.GlobalColor.transparent)
            self._kept = (key, 0.0, picture)
        _, before, picture = self._kept
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setTransform(self._place(drawn))
        drawn.paint_cooled(painter, before, seconds)
        painter.end()
        self._kept = (key, seconds, picture)
        return picture

    def keyPressEvent(self, _event) -> None:
        self.skip()

    def mousePressEvent(self, _event) -> None:
        self.skip()

    def dragEnterEvent(self, _event) -> None:
        self.skip()  # a folder can be dropped on the window as soon as it is there


class Home(QWidget):
    """The only window of the program. The opening fills it first, and then what was loaded."""

    _arrived = Signal(object, object)  # what builds the inside, or what went wrong

    def __init__(self, load: Callable[[], Callable[[QWidget, Callable], QWidget]], foot: int = 0):
        """`foot` is the height of what the window has under the disc's room, if anything."""
        super().__init__()
        self._switch = sys.getswitchinterval()
        self._load, self.inside, self.failure, self.closed = load, None, None, False
        self.setWindowTitle(NAME)
        self.resize(fit(self, *SIZE))
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        self.opening = Opening(self, foot)
        self.opening.setFocus()
        self.opening.over.connect(self._opened)
        self._arrived.connect(self._build)

    def begin(self) -> None:
        """Show the window and load the rest behind the drawing."""
        sys.setswitchinterval(0.001)  # the drawing does not wait long for the loading
        self.show()
        self.opening.start()
        self.opening.repaint()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            self._arrived.emit(self._load(), None)
        except Exception as error:
            self._arrived.emit(None, error)

    def _build(self, build, error) -> None:
        if self.closed:
            return
        try:
            if error:
                raise error
            self.inside = build(self, self.opening.advance)
        except Exception as wrong:
            self._fail(wrong)
            return
        self.layout().addWidget(self.inside)
        self.opening.raise_()
        sys.setswitchinterval(self._switch)
        # First the window under the drawing gets its place, then the drawing lets go.
        QTimer.singleShot(0, self, lambda: self.opening.let_go(self.inside))

    def _fail(self, error: Exception) -> None:
        """Nothing stays on the screen. Whoever started the program gets the error, and tells it."""
        self.failure = error
        self.opening.hide()
        self.hide()
        QApplication.exit(1)

    def _opened(self) -> None:
        waiting = self.inside.focusWidget()
        if waiting:
            waiting.setFocus(Qt.FocusReason.OtherFocusReason)

    def resizeEvent(self, _event) -> None:
        self.opening.setGeometry(self.rect())

    def paintEvent(self, _event) -> None:
        QPainter(self).fillRect(self.rect(), QColor(look().paper))

    # What Windows only tells to the outer window, the inside wants to know too.

    def closeEvent(self, event) -> None:
        if self.inside:
            self.inside.closeEvent(event)
        self.closed = event.isAccepted()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            if self.inside:
                self.inside.changeEvent(event)
                self.update()
