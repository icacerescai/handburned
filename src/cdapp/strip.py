"""The dark strip of the simulated burner. People who burn real discs never see it."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from .burning import Problem
from .controls import Choice
from .disc import Disc
from .samples import sample
from .simulator import Scene, SimulatedBurner
from .songs import Button
from .theme import typed
from .words import Words


class Strip(QWidget):
    chosen = Signal(Disc)

    def __init__(self, parent: QWidget, burner: SimulatedBurner):
        super().__init__(parent, objectName="strip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        line = QHBoxLayout(self, spacing=6)
        line.setContentsMargins(16, 0, 16, 0)
        self.label = typed(QLabel(), 13)
        self.fits, self.long = typed(Button(), 13), typed(Button(), 13)
        self.fits.clicked.connect(lambda: self._choose())
        self.long.clicked.connect(lambda: self._choose(too_long=True))
        self.question, self.outcome = typed(QLabel(), 13), typed(Choice(), 13)
        for outcome in (None, *Scene, *Problem):
            self.outcome.addItem("", outcome)
        self.outcome.currentIndexChanged.connect(lambda: burner.pretend(self.outcome.currentData()))
        line.addWidget(self.label)
        line.addStretch()
        for widget in (self.fits, self.long, self.question, self.outcome):
            line.addWidget(widget)

    def _choose(self, too_long: bool = False) -> None:
        self.chosen.emit(sample(too_long, self.language))

    def refresh(self, words: Words, enabled: bool) -> None:
        self.language = words.language
        self.label.setText(words("sim.label"))
        self.fits.setText(words("sim.sample"))
        self.long.setText(words("sim.long"))
        self.question.setText(words("sim.outcome"))
        self.outcome.setAccessibleName(words("sim.outcome"))
        for index in range(self.outcome.count()):
            outcome = self.outcome.itemData(index)
            if isinstance(outcome, Problem):
                text = words(f"problem.{outcome.value}")
            else:
                text = words(f"sim.{outcome.value if outcome else 'good'}")
            self.outcome.setItemText(index, text)
        for widget in (self.fits, self.long, self.outcome):
            widget.setEnabled(enabled)
