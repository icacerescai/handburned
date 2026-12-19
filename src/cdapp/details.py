"""Technical details, for people who ask to see them: what is happening, and two choices."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .burning import Stage
from .controls import Check, Choice
from .engine import Choices
from .songs import Button
from .theme import scaled, typed
from .words import Words


class Details(QWidget):
    def __init__(self, parent: QWidget, choices: Choices):
        super().__init__(parent)
        self.choices = choices
        self.record: Path | None = None
        self.offered: list[int] | None = None  # None until there is a disc
        self.automatic: int | None = None
        self.speed_label = typed(QLabel(), 15)
        self.speed = typed(Choice(), 15)
        self.speed.activated.connect(self._choose_speed)
        self.speed_label.setBuddy(self.speed)
        self.why = typed(QLabel(wordWrap=True), 13)
        self.rehearse = typed(Check(), 15)
        self.rehearse.setChecked(choices.rehearse)
        self.rehearse.toggled.connect(lambda on: setattr(choices, "rehearse", on))
        self.rehearse_why = typed(QLabel(wordWrap=True), 13)
        for label in (self.why, self.rehearse_why):
            label.setProperty("tone", "quiet")
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setTabChangesFocus(True)
        column = QVBoxLayout(self, spacing=6)
        column.setContentsMargins(0, 0, 0, 0)
        line = QHBoxLayout(spacing=12)
        line.addWidget(self.speed_label)
        line.addWidget(self.speed)
        line.addStretch()
        column.addLayout(line)
        column.addWidget(self.why)
        column.addSpacing(8)
        column.addWidget(self.rehearse, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(self.rehearse_why)
        column.addSpacing(12)
        column.addWidget(self.log, 1)
        self.open_record = typed(Button(), 14)
        self.open_record.clicked.connect(self._open_record)
        column.addWidget(self.open_record, 0, Qt.AlignmentFlag.AlignLeft)

    def start(self) -> None:
        self.log.clear()
        self.offered = None

    def offer(self, speeds: list[int], automatic: int | None) -> None:
        self.offered, self.automatic = speeds, automatic

    def _open_record(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.record)))

    def _choose_speed(self) -> None:
        self.choices.speed = self.speed.currentData()

    def refresh(self, words: Words, stage: Stage | None, record: Path | None) -> None:
        self.record = record
        self.open_record.setText(words("record.open"))
        self.open_record.setVisible(record is not None)
        self.speed_label.setText(words("speed.label"))
        self.speed.setAccessibleName(words("speed.label"))
        auto = (
            words("speed.auto.known", n=self.automatic)
            if self.offered and self.automatic
            else words("speed.auto")
        )
        items = [(auto, None), *((f"{speed}x", speed) for speed in self.offered or [])]
        if items != [(self.speed.itemText(i), self.speed.itemData(i)) for i in self._places()]:
            self.speed.clear()
            for text, speed in items:
                self.speed.addItem(text, speed)
        self.speed.setCurrentIndex(max(0, self.speed.findData(self.choices.speed)))
        if self.offered is None:
            why = words("speed.before")
        elif self.offered:
            why = words("speed.why", speeds=words.each([f"{speed}x" for speed in self.offered]))
        else:
            why = words("speed.unknown")
        self.why.setText(why)
        self.speed.setAccessibleDescription(why)
        self.rehearse.setText(words("rehearse"))
        self.rehearse_why.setText(words("rehearse.hint"))
        self.rehearse.setAccessibleDescription(words("rehearse.hint"))
        self.log.setAccessibleName(words("log"))
        fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        fixed.setPixelSize(scaled(12))
        self.log.setFont(fixed)
        # A choice counts until the laser starts, and again when the job is over.
        rehearsed = stage in (Stage.REHEARSING, Stage.RELOADING)
        open_to_change = stage is None or stage.over or (stage.can_stop and not rehearsed)
        self.speed.setEnabled(open_to_change)
        self.rehearse.setEnabled(open_to_change)

    def _places(self) -> range:
        return range(self.speed.count())
