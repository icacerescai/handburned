"""The list of songs: correct a name, change the order, or leave a song out.

Every widget is born inside another one. Shown without a parent, it would be a window for a moment.
"""

from html import escape

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import cdtext
from .cdtext import Fate, OnCd
from .disc import Disc, Track
from .theme import look, scaled, typed
from .words import Words


def clock(seconds: float) -> str:
    whole = round(seconds)
    return f"{whole // 60}:{whole % 60:02}"


class Button(QPushButton):
    """Enter presses it too. The focus ring appears only for people using the keyboard."""

    by_keyboard = False

    def focusInEvent(self, event) -> None:
        tabbed = event.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
        )
        self._ring(tabbed or Button.by_keyboard)
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        self._ring(False)
        super().focusOutEvent(event)

    def _ring(self, shown: bool) -> None:
        self.setProperty("ring", shown)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        Button.by_keyboard = False
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        Button.by_keyboard = True
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)


class LeaveButton(Button):
    """A cross to leave a song out, a plus to put it back."""

    crossed = True

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(look().quiet), 1.8 * look().scale)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.translate(self.rect().center())
        painter.rotate(45 if self.crossed else 0)
        arm = scaled(6)
        painter.drawLine(-arm, 0, arm, 0)
        painter.drawLine(0, -arm, 0, arm)


class CdName(QWidget):
    """What the CD will say. It appears only under a name that a CD cannot hold as it is."""

    edited = Signal(str)

    def __init__(self, parent: QWidget, over: QLineEdit, labelled: bool = True):
        super().__init__(parent)
        self.over, self.on_cd = over, None
        column = QVBoxLayout(self, spacing=2)
        column.setContentsMargins(8, 0, 0, 4)
        line = QHBoxLayout(spacing=8)
        self.label = typed(QLabel(self), 13)
        self.label.setProperty("tone", "quiet")
        self.label.setVisible(labelled)
        self.field = typed(QLineEdit(self), 14)
        self.field.setProperty("kind", "cd")
        self.field.textEdited.connect(self.edited)
        self.field.editingFinished.connect(self._fill)
        line.addWidget(self.label)
        line.addWidget(self.field, 1)
        self.refused = typed(QLabel(self), 13)
        self.refused.setProperty("tone", "warn")
        self.refused.setWordWrap(True)
        column.addLayout(line)
        column.addWidget(self.refused)

    def refresh(self, words: Words, on_cd: OnCd | None, other: str) -> None:
        """Without `on_cd`, this name does not go on the CD."""
        self.on_cd, name = on_cd, self.over.text()
        self.setVisible(on_cd is not None and on_cd.fate is not Fate.SAME and bool(name.strip()))
        self.field.setAccessibleName(words("cd.name.for", name=name))
        if not on_cd:
            return
        wanted, emptied = other or on_cd.offered, self.field.hasFocus() and not other
        if self.field.text() != wanted and not (emptied and not self.field.text()):
            self.field.setText(wanted)
            self.field.setCursorPosition(0)
        alone = on_cd.offered or on_cd.plain
        self.field.setPlaceholderText(alone)
        self.label.setText(words("cd.name"))
        refused = not cdtext.fits(other)
        self.refused.setText(words("cd.name.refused", name=alone))
        self.refused.setVisible(refused)
        self.field.setAccessibleDescription(
            self.refused.text() if refused else words("cd.name.empty", name=alone)
        )

    def _fill(self) -> None:
        """Leaving it empty brings the suggestion back."""
        if self.on_cd and not self.field.text():
            self.field.setText(self.on_cd.offered)

    def review(self) -> None:
        """Take the person to where this name can be written."""
        field = self.field if not self.isHidden() else self.over
        field.setFocus(Qt.FocusReason.TabFocusReason)
        field.selectAll()


class Row(QWidget):
    toggled = Signal()
    pointed = Signal(object)  # this row, or None
    done = Signal(object)  # Enter was pressed in this field
    dragged = Signal(object, object)  # this row and the pointer, or None when it is let go
    stepped = Signal(object, int)  # this row, one place up or down
    renamed = Signal()

    def __init__(self, parent: QWidget, disc: Disc, track: Track, show_artist: bool, words: Words):
        super().__init__(parent)
        self.disc, self.track, self.words = disc, track, words
        self.show_artist = show_artist
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        grid = QGridLayout(self, horizontalSpacing=8, verticalSpacing=0)
        grid.setContentsMargins(0, 3, 4, 4)
        self.number = typed(QLabel(self), 14)
        self.number.setCursor(Qt.CursorShape.OpenHandCursor)
        self.number.installEventFilter(self)
        self.number.setProperty("tone", "quiet")
        self.number.setFixedWidth(scaled(26))
        self.number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.title = typed(QLineEdit(track.title, self), 15, QFont.Weight.Medium)
        self.title.setCursorPosition(0)
        self.artist = typed(QLineEdit(track.artist, self), 13)
        self.artist.setCursorPosition(0)
        self.artist.setVisible(show_artist)
        self.cd_title = CdName(self, self.title)
        self.cd_artist = CdName(self, self.artist, labelled=False)
        for field, keep in (
            (self.title.textEdited, lambda text: setattr(track, "title", text)),
            (self.artist.textEdited, lambda text: setattr(track, "artist", text)),
            (self.cd_title.edited, lambda text: setattr(track, "cd_title", text)),
            (self.cd_artist.edited, lambda text: disc.cd_artists.update({track.artist: text})),
        ):
            field.connect(keep)
            field.connect(self.renamed)
        length = typed(QLabel(clock(track.seconds), self), 14)
        length.setProperty("tone", "quiet")
        self.leave = LeaveButton(self)
        self.leave.setFixedSize(scaled(32), scaled(32))
        self.leave.clicked.connect(self._toggle)
        for column, widget in enumerate((self.number, self.title, self.artist, length, self.leave)):
            grid.addWidget(widget, 0, column)
        grid.addWidget(self.cd_title, 1, 1)
        grid.addWidget(self.cd_artist, 1, 2)
        grid.setColumnStretch(1, 3)
        grid.setColumnStretch(2, 2 if show_artist else 0)
        for child in self.stops():
            child.installEventFilter(self)
        for field in self.fields():
            field.returnPressed.connect(lambda field=field: self.done.emit(field))

    def fields(self) -> tuple[QLineEdit, ...]:
        return self.title, self.cd_title.field, self.artist, self.cd_artist.field

    def stops(self) -> tuple[QWidget, ...]:
        """Where Tab stops, in order."""
        return *self.fields(), self.leave

    def _toggle(self) -> None:
        self.track.included = not self.track.included
        self.toggled.emit()

    def show_place(self, place: int, number: int | None) -> None:
        self.number.setText(str(number) if number else "")
        self.title.setAccessibleName(self.words("track.title", n=place))
        self.artist.setAccessibleName(self.words("track.artist", n=place))
        self._refresh_cd_names(number)
        for field in self.fields():
            field.setEnabled(number is not None)
        key = "track.leave" if self.track.included else "track.return"
        self.leave.crossed = self.track.included
        self.leave.update()
        self.leave.setAccessibleName(self.words(key, name=self.track.title))
        self.leave.setToolTip(f"<span>{escape(self.leave.accessibleName())}</span>")
        self.number.setToolTip(self.words("track.move"))
        for child in (self.title, self.artist, self.leave):
            child.setAccessibleDescription(self.words("track.move"))

    def _refresh_cd_names(self, number: int | None) -> None:
        disc, track = self.disc, self.track
        self.title.setPlaceholderText(f"Track {number or 1}")
        title = artist = None
        if number:
            title = cdtext.song_title(disc, track, number)
            if self.show_artist and track.artist.strip():
                artist = cdtext.artist(disc, track.artist)
        self.cd_title.refresh(self.words, title, track.cd_title)
        self.cd_artist.refresh(self.words, artist, disc.cd_artists.get(track.artist, ""))

    def hold(self, held: bool) -> None:
        shape = Qt.CursorShape.ClosedHandCursor if held else Qt.CursorShape.OpenHandCursor
        self.number.setCursor(shape)
        self.setProperty("held", held)
        self.style().unpolish(self)
        self.style().polish(self)

    def eventFilter(self, child, event) -> bool:
        kind = event.type()
        if child is self.number:
            left = Qt.MouseButton.LeftButton
            if kind == QEvent.Type.MouseButtonPress and event.button() == left:
                self.hold(True)
                return True
            if kind == QEvent.Type.MouseMove and event.buttons() & left:
                self.dragged.emit(self, event.globalPosition().toPoint())
                return True
            if kind == QEvent.Type.MouseButtonRelease:
                self.hold(False)
                self.dragged.emit(self, None)
                return True
        elif kind == QEvent.Type.FocusIn:
            self.pointed.emit(self)
        elif kind == QEvent.Type.FocusOut:
            self.pointed.emit(None)
        elif kind == QEvent.Type.KeyPress and event.modifiers() & Qt.KeyboardModifier.AltModifier:
            step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
            if step:
                self.stepped.emit(self, step)
                return True
        return False

    def enterEvent(self, _event) -> None:
        self.pointed.emit(self)

    def leaveEvent(self, _event) -> None:
        self.pointed.emit(None)


class SongList(QScrollArea):
    changed = Signal()
    pointed = Signal(object)  # position among the songs on the disc, or None
    moved = Signal(str, int)  # name and new place, once the song stays there

    def __init__(self, after: QWidget):
        super().__init__(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.viewport().setAutoFillBackground(False)
        self.after = after  # the control that Tab leaves to come here
        self.rows: list[Row] = []
        self.various = False  # whether each song shows its own artist

    def show_disc(self, disc: Disc, words: Words) -> None:
        self.disc, self.various = disc, disc.various
        self.setAccessibleName(words("songs"))
        body = QWidget(objectName="songs")
        column = self._column = QVBoxLayout(body, spacing=0)
        column.setContentsMargins(0, 0, 6, 0)
        self.rows = [Row(body, disc, track, self.various, words) for track in disc.tracks]
        for row in self.rows:
            for change in (row.toggled, row.renamed):
                change.connect(self.renumber)
                change.connect(self.changed)
            row.pointed.connect(self._point)
            row.done.connect(self._next_name)
            row.dragged.connect(self._drag)
            row.stepped.connect(self._step)
            column.addWidget(row)
        column.addStretch()
        self.setWidget(body)
        self._order_tabs()
        self.renumber()

    def _drag(self, row: Row, pointer) -> None:
        """The row goes where the pointer is, and the others make room for it."""
        if pointer is None:
            self.moved.emit(row.track.title, self.rows.index(row) + 1)
            return
        y = self.widget().mapFromGlobal(pointer).y()
        here = self.rows.index(row)
        above = sum(other.geometry().center().y() < y for other in self.rows if other is not row)
        if above != here:
            self._move(here, above)
        self.ensureWidgetVisible(row, 0, row.height())

    def _step(self, row: Row, step: int) -> None:
        here = self.rows.index(row)
        if 0 <= here + step < len(self.rows):
            self._move(here, here + step)
            self._point(row)
            self.ensureWidgetVisible(row, 0, row.height())
            self.moved.emit(row.track.title, here + step + 1)

    def _move(self, start: int, end: int) -> None:
        self.disc.move(start, end)
        row = self.rows.pop(start)
        self.rows.insert(end, row)
        self._column.removeWidget(row)
        self._column.insertWidget(end, row)
        self._column.activate()
        self.renumber()
        self.changed.emit()
        self._order_tabs()

    def _order_tabs(self) -> None:
        """Tab follows the order on the screen."""
        stops = [each for row in self.rows for each in row.stops()]
        for before, after in zip([self.after, *stops], stops, strict=False):
            QWidget.setTabOrder(before, after)

    def cd_names(self) -> list[CdName]:
        return [name for row in self.rows for name in (row.cd_title, row.cd_artist)]

    def review(self, name: CdName) -> None:
        self._column.activate()
        name.review()
        row = name.parentWidget()
        self.ensureWidgetVisible(row, 0, row.height())

    def renumber(self) -> None:
        number = 0
        for place, row in enumerate(self.rows, 1):
            number += row.track.included
            row.show_place(place, number if row.track.included else None)

    def _point(self, row: Row | None) -> None:
        chosen = [r for r in self.rows if r.track.included]
        self.pointed.emit(chosen.index(row) if row in chosen else None)

    def _next_name(self, field: QLineEdit) -> None:
        """Enter goes down the column, as in a spreadsheet."""
        columns = zip(*(row.fields() for row in self.rows), strict=True)
        fields = [
            each for column in columns for each in column if each.isVisible() and each.isEnabled()
        ]
        after = fields[(fields.index(field) + 1) % len(fields)]
        after.setFocus(Qt.FocusReason.TabFocusReason)
        self.ensureWidgetVisible(after, 0, 40)
