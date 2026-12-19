"""One window, three steps: choose the music, see the disc, burn it."""

import threading
import time
from enum import Enum
from math import ceil, cos, pi
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QFont,
    QFontMetrics,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFileDialog,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from . import cdtext
from .brand import NAME
from .burning import Problem, Progress, Stage
from .cdtext import Fate
from .details import Details
from .disc import Disc
from .disc_view import DiscView, curve
from .folder import FolderError, Trouble, read_folder
from .opening import SIZE, STRIP
from .pace import Pace
from .simulator import SimulatedBurner
from .songs import Button, CdName, SongList
from .strip import Strip
from .theme import (
    dress,
    fit,
    follow_windows,
    font,
    motion_allowed,
    retype,
    scaled,
    set_tone,
    style,
    typed,
)
from .watch import Kind, Seen
from .words import Words

MARGIN = 40
BREATH = 2.4  # seconds
SMALLEST_DISC = 80
WORDS_HEIGHT = 178  # under the disc, so that it keeps its place while the sentences change


class Step(Enum):
    CHOOSE = 1
    DISC = 2
    BURN = 3


def short(name: str, most: int = 80) -> str:
    """Enough to know which song it is, without taking the place of the disc."""
    return name if len(name) <= most else name[: most - 1].rstrip() + "…"


def balance(label: QLabel, width: int) -> int:
    """Side margin that makes wrapped lines about equally long, with no word left alone."""
    metrics = QFontMetrics(label.font())

    def height(inside: int) -> int:
        flags = Qt.TextFlag.TextWordWrap
        return metrics.boundingRect(0, 0, inside, 1000, flags, label.text()).height()

    if height(width) == height(10_000):
        return 0
    margin = 0
    while margin < width // 4 and height(width - 2 * (margin + 8)) == height(width):
        margin += 8
    return margin


class Window(QWidget):
    folder_read = Signal(int, object)  # request number, Disc or FolderError

    def __init__(self, burner, words: Words, parent=None, breathe=lambda: None):
        """`breathe` is called between the long parts, so that the opening does not stop."""
        super().__init__(parent, objectName="window")
        self._breathe = breathe
        self.burner, self.words = burner, words
        self.step, self.disc = Step.CHOOSE, None
        self.progress: Progress | None = None
        self.trouble: FolderError | None = None
        self.seen: Seen | None = None  # the burner and its disc, before burning
        self.reading = self.hovering = self.details_open = False
        self._request = 0
        self._announced = ""
        self.setWindowTitle(NAME)
        self.setAcceptDrops(True)
        self._build()
        breathe()
        self._dress()
        breathe()
        self.resize(fit(self, *SIZE))
        self.folder_read.connect(self._folder_done)
        burner.progress.connect(self._on_progress)
        burner.printed.connect(self.details.log.appendPlainText)
        burner.speeds.connect(self._on_speeds)
        burner.seen.connect(self._on_seen)
        self.pace: Pace | None = None
        self.burnt = 0.0  # fraction of the music shown as burned
        self._watch = QElapsedTimer()
        self._beat = QTimer(self, interval=100)
        self._beat.timeout.connect(self._keep_pace)
        self._finish = QVariantAnimation(self, duration=700)
        self._finish.setEasingCurve(curve(0.23, 1, 0.32, 1))
        self._finish.setEndValue(1.0)
        self._finish.valueChanged.connect(self._cool)
        QShortcut(QKeySequence.StandardKey.Open, self, self.choose_folder)
        self.go(Step.CHOOSE)

    def _dress(self) -> None:
        """Take the size of the text and the colours from Windows."""
        dress(QApplication.instance())
        self.setStyleSheet(style())
        retype(self)
        self.setMinimumSize(fit(self, 900, 640))
        if self.disc:
            self.songs.show_disc(self.disc, self.words)

    # Building

    def _build(self) -> None:
        self.view = DiscView(self)
        self.steps = [QLabel(self) for _ in Step]
        self.language = typed(Button(self), 14, QFont.Weight.Medium)
        self.language.clicked.connect(self._switch_language)

        # Under the disc: one sentence, its explanation, and what can be done.
        self.saying = QWidget(self)
        column = QVBoxLayout(self.saying, spacing=6)
        column.setContentsMargins(0, 0, 0, 0)
        self.headline = typed(QLabel(), 28, QFont.Weight.DemiBold, 96)
        self.hint, self.more, self.source = (typed(QLabel(), 15) for _ in range(3))
        for label in self._sentences():
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            column.addWidget(label)
            if label is not self.headline:
                label.setProperty("tone", "quiet")
        self.picks = QVBoxLayout(spacing=8)  # one button for each burner
        self.picks.setContentsMargins(0, 10, 0, 0)
        column.addLayout(self.picks)
        actions = self.actions = QHBoxLayout(spacing=8)
        actions.setContentsMargins(0, 10, 0, 0)
        self.main = typed(Button(), 16, QFont.Weight.DemiBold)
        self.main.setProperty("kind", "main")
        self.side = typed(Button(), 15, QFont.Weight.Medium)
        actions.addStretch()
        for button in (self.main, self.side):
            actions.addWidget(button, 0, Qt.AlignmentFlag.AlignCenter)
        actions.addStretch()
        column.addLayout(actions)
        column.addStretch()
        self.main.clicked.connect(self._main_action)
        self.side.clicked.connect(self._side_action)

        # At the bottom: the burner and its disc, as they come and go.
        self.place = typed(QLabel(self), 14)
        self.place.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.place.setWordWrap(True)
        self.place.setTextFormat(Qt.TextFormat.PlainText)
        self.place.setProperty("tone", "quiet")

        # Beside the disc: the names and the songs.
        self._breathe()
        self.sleeve = QWidget(self)
        column = QVBoxLayout(self.sleeve, spacing=2)
        column.setContentsMargins(0, 0, 0, 0)
        self.title = typed(QLineEdit(self.sleeve), 28, QFont.Weight.Bold, 84)
        self.cd_title = CdName(self.sleeve, self.title)
        self.artist = typed(QLineEdit(self.sleeve), 17)
        self.cd_artist = CdName(self.sleeve, self.artist)
        for field, keep in (
            (self.title.textEdited, lambda text: setattr(self.disc, "title", text)),
            (self.artist.textEdited, self._name_artist),
            (self.cd_title.edited, lambda text: setattr(self.disc, "cd_title", text)),
            (
                self.cd_artist.edited,
                lambda text: self.disc.cd_artists.update({self.disc.artist: text}),
            ),
        ):
            field.connect(keep)
            field.connect(self._renamed)
        self.names = typed(QLabel(), 13)
        self.names.setWordWrap(True)
        self.names.setContentsMargins(10, 4, 0, 10)
        self.songs = SongList(after=self.cd_artist.field)
        self.songs.changed.connect(self.refresh)
        self.songs.pointed.connect(self._highlight)
        self.songs.moved.connect(self._tell_move)
        self._breathe()
        # Right above the button that burns, so nobody finds out afterwards.
        told = QHBoxLayout(spacing=8)
        told.setContentsMargins(10, 12, 0, 0)
        self.notice = typed(QLabel(), 14, QFont.Weight.Medium)
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.review = typed(Button(), 14, QFont.Weight.Medium)
        self.review.setProperty("kind", "pick")
        self.review.clicked.connect(self._review_names)
        told.addWidget(self.notice, 1)
        told.addWidget(self.review, 0, Qt.AlignmentFlag.AlignVCenter)
        foot = QHBoxLayout(spacing=8)
        foot.setContentsMargins(0, 14, 0, 0)
        self.other = typed(Button(), 15, QFont.Weight.Medium)
        self.other.clicked.connect(self.choose_folder)
        self.burn = typed(Button(), 16, QFont.Weight.DemiBold)
        self.burn.setProperty("kind", "main")
        self.burn.clicked.connect(self.start_burning)
        foot.addWidget(self.other)
        foot.addStretch()
        foot.addWidget(self.burn)
        for widget in (self.title, self.cd_title, self.artist, self.cd_artist, self.names):
            column.addWidget(widget)
        column.addWidget(self.songs, 1)
        column.addLayout(told)
        column.addLayout(foot)

        self._breathe()
        self.details_button = typed(Button(self), 14)
        self.details_button.clicked.connect(self._toggle_details)
        self.details = Details(self, self.burner.choices)
        # While the disc changes place, the words wait and then appear.
        self.fades = []
        for panel in (self.saying, self.sleeve, self.details):
            panel.setGraphicsEffect(QGraphicsOpacityEffect(panel, enabled=False))
            self.fades.append(panel.graphicsEffect())
        self.view.moving.connect(self._fade)
        self.strip = None
        if isinstance(self.burner, SimulatedBurner):
            self.strip = Strip(self, self.burner)
            self.strip.chosen.connect(self.use_disc)

    def _sentences(self) -> tuple[QLabel, ...]:
        return self.headline, self.hint, self.more, self.source

    def _fade(self, t: float) -> None:
        for fade in self.fades:
            fade.setEnabled(t < 1)
            fade.setOpacity(max(0.0, 2 * t - 1))

    # Moving between steps

    def go(self, step: Step) -> None:
        self.step = step
        self.view.highlight = None
        self.refresh(animate=True)
        target = self.title if step is Step.DISC else self.main
        if step is Step.BURN:
            target = self.side
        target.setFocus(Qt.FocusReason.OtherFocusReason)
        if step is Step.DISC:
            self.title.deselect()
            self.title.setCursorPosition(0)

    @property
    def busy(self) -> bool:
        return self.step is Step.BURN and not (self.progress and self.progress.stage.over)

    def choose_folder(self) -> None:
        if not self.busy and not self.reading:
            chosen = QFileDialog.getExistingDirectory(self, self.words("choose.button"))
            if chosen:
                self.open_folder(Path(chosen))

    def open_folder(self, folder: Path) -> None:
        self.trouble, self.reading, self.hovering = None, True, False
        self._request += 1
        self.go(Step.CHOOSE)
        threading.Thread(target=self._read, args=(self._request, folder), daemon=True).start()

    def _read(self, request: int, folder: Path) -> None:
        try:
            result = read_folder(folder)
            cdtext.all_names(result)  # reading Japanese is slow the first time
        except FolderError as error:
            result = error
        except OSError:
            result = FolderError(Trouble.UNREADABLE, folder.name)
        self.folder_read.emit(request, result)

    def _folder_done(self, request: int, result) -> None:
        if request != self._request:
            return
        self.reading = False
        if isinstance(result, FolderError):
            self.trouble = result
            self.go(Step.CHOOSE)
        else:
            self.use_disc(result)

    def use_disc(self, disc: Disc) -> None:
        if self.busy:
            return
        self._request += 1  # a folder still being read no longer counts
        self.reading, self.trouble, self.disc, self.progress = False, None, disc, None
        self.title.setText(disc.title)
        self.artist.setText(disc.artist)
        self.songs.show_disc(disc, self.words)
        self.go(Step.DISC)

    def _name_artist(self, name: str) -> None:
        """When no song shows its own artist, this field is the one for all of them."""
        if not self.songs.various:
            for track in self.disc.tracks:
                track.artist = name
        self.disc.artist = name

    def _review_names(self) -> None:
        """To the first name that is missing, or that was changed, or that is too long."""
        names = [self.cd_title, self.cd_artist, *self.songs.cd_names()]
        limit = cdtext.longest(self.disc)
        for wrong in (
            lambda on_cd: on_cd.fate is Fate.MISSING,
            lambda on_cd: on_cd.fate is Fate.WRITTEN,
            lambda on_cd: len(on_cd.text) > limit,
        ):
            for name in names:
                if name.on_cd and wrong(name.on_cd):
                    if name in names[:2]:
                        name.review()
                    else:
                        self.songs.review(name)
                    return

    def _renamed(self) -> None:
        self.songs.renumber()
        self.refresh()

    def start_burning(self) -> None:
        if not self.disc or not self.disc.ready or self.busy:
            return
        self.details.start()
        self._finish.stop()
        self.burnt, self.pace = 0.0, None
        self.progress = Progress(Stage.FINDING)
        self.seen = None  # from here on, the burn tells
        self.go(Step.BURN)
        self.burner.start(self.disc)

    def _main_action(self) -> None:
        if self.step is Step.CHOOSE:
            self.choose_folder()
            return
        if self.progress.stage is Stage.ASKING:
            self.burner.answer(Stage.ASKING, True)
            return
        # A pretend failure happens once, so that trying again shows the way out.
        if self.strip and self.progress.stage is Stage.FAILED:
            self.strip.outcome.setCurrentIndex(0)
        self.start_burning()

    def _side_action(self) -> None:
        stage = self.progress.stage
        if stage is Stage.READY:
            self.disc = self.progress = None
            self.go(Step.CHOOSE)
        elif stage is Stage.FAILED or (stage.can_stop and self.burner.stop()):
            self.progress = None
            self.go(Step.DISC)

    def _on_progress(self, progress: Progress) -> None:
        before, self.progress = self.progress, progress
        changed = not before or before.stage is not progress.stage
        if progress.stage is Stage.BURNING:
            if changed:
                self.pace = Pace(self.disc.seconds, progress.speed)
                self._watch.start()
                self._beat.start()
            self.pace.report(progress.sent)
        elif changed:
            self._beat.stop()
            if before and before.stage is Stage.BURNING and not progress.problem:
                self._complete()
        if progress.stage is Stage.CHOOSING:
            self._offer_drives()
        self.refresh(animate=changed)
        if changed and progress.stage is Stage.CHOOSING:
            self.picks.itemAt(0).widget().setFocus(Qt.FocusReason.OtherFocusReason)
        elif changed and progress.stage.can_stop and not self.focusWidget():
            self.side.setFocus(Qt.FocusReason.OtherFocusReason)
        if changed and progress.stage is Stage.READY:
            self.view.catch_light()
        if changed and progress.stage.over:
            self.main.setFocus(Qt.FocusReason.OtherFocusReason)

    def _offer_drives(self) -> None:
        self._clear_picks()
        for drive in self.progress.drives:
            button = typed(Button(f"{drive.name} ({drive.device})"), 15, QFont.Weight.Medium)
            button.setProperty("kind", "pick")
            button.clicked.connect(
                lambda _=False, drive=drive: self.burner.answer(Stage.CHOOSING, drive)
            )
            self.picks.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
            button.show()

    def _clear_picks(self) -> None:
        while item := self.picks.takeAt(0):
            if item.widget().hasFocus():
                self.setFocus()
            item.widget().hide()
            item.widget().deleteLater()

    def _on_speeds(self, offered: list[int], automatic: int | None) -> None:
        self.details.offer(offered, automatic)
        self.refresh()

    def _on_seen(self, seen: Seen) -> None:
        before, self.seen = self.seen, seen
        self.refresh()
        if self.step is not Step.BURN and before and seen.kind is not Kind.READING:
            self._say(self.place.text())

    def _heat(self) -> float:
        """The edge breathes slowly while it burns. With less movement, it is still."""
        if not motion_allowed():
            return 1.0
        return 0.9 + 0.1 * cos(time.monotonic() * 2 * pi / BREATH)

    def _keep_pace(self) -> None:
        self.pace.tick(self._watch.restart() / 1000 * self.burner.faster)
        self._fill(self.pace.shown)

    def _complete(self) -> None:
        """Only the burner can say that the disc is done."""
        if motion_allowed() and self.isVisible():
            self._finish.setStartValue(self.burnt)
            self._finish.start()
        else:
            self.burnt = 1.0

    def _cool(self, fraction: float) -> None:
        """The last millimetre is written, and the edge loses its heat."""
        left = 1 - self._finish.startValue()
        self.view.heat = (1 - fraction) / left if left else 0.0
        self._fill(fraction)

    def _fill(self, fraction: float) -> None:
        self.burnt = fraction
        self.refresh()

    # Showing

    def _switch_language(self) -> None:
        self.words.switch()
        if self.disc:
            self.songs.show_disc(self.disc, self.words)
        self.refresh()

    def _highlight(self, position: int | None) -> None:
        self.view.highlight = position
        self.view.update()

    def _tell_move(self, name: str, place: int) -> None:
        self._say(
            self.words("track.moved", name=name or self.words("track.title", n=place), n=place)
        )

    def _toggle_details(self) -> None:
        self.details_open = not self.details_open
        self.refresh(animate=True)

    def refresh(self, animate: bool = False) -> None:
        words, step = self.words, self.step
        names = ("step.choose", "step.disc", "step.burn")
        for label, each, key in zip(self.steps, Step, names, strict=True):
            now = each is step
            label.setText(f"{each.value}  {words(key)}")
            label.setFont(font(scaled(15), QFont.Weight.Bold if now else QFont.Weight.Normal))
            label.setAccessibleName(
                words("step.now", n=each.value, name=words(key)) if now else label.text()
            )
            set_tone(label, "" if now else "quiet")
        self.language.setText(words("language.other"))
        self.language.setAccessibleName(words("language.name"))
        if self.strip:
            self.strip.refresh(words, enabled=not self.busy)

        burning = step is Step.BURN
        self.sleeve.setVisible(step is Step.DISC)
        stage = self.progress.stage if burning else None
        if stage is not Stage.CHOOSING:
            self._clear_picks()
        main = (step is Step.CHOOSE and not self.reading) or (
            burning and (not self.busy or stage is Stage.ASKING)
        )
        side = burning and (not self.busy or stage.can_stop)
        for button, shown in ((self.main, main), (self.side, side)):
            if not shown and button.hasFocus():
                self.setFocus()  # otherwise Qt gives the focus to an unrelated button
            button.setVisible(shown)
        self.details_button.setVisible(burning)
        self.details_button.setText(
            words("burn.details.hide" if self.details_open else "burn.details")
        )
        self.details.refresh(words, stage, self.burner.record)
        self.details.setVisible(burning and self.details_open)

        self.more.clear()
        self.source.clear()
        set_tone(self.headline, "")
        self.view.bounds = self.disc.bounds() if self.disc and step is not Step.CHOOSE else []
        problem = self.progress.problem if burning else None
        self.view.burnt = self.burnt * self.disc.seconds if burning else 0.0
        if stage is Stage.BURNING:
            self.view.heat = self._heat()
        elif self._finish.state() != QVariantAnimation.State.Running:
            self.view.heat = 0.0
        self.view.verifying = stage is Stage.VERIFYING
        self.view.checked = stage in (Stage.EJECTING, Stage.READY)
        away = (Stage.FINDING, Stage.CHOOSING, Stage.WAITING, Stage.RELOADING)
        no_burner = (Problem.MISSING, Problem.NO_BURNER, Problem.NO_ANSWER)
        self.view.present = stage not in away and problem not in no_burner
        self.view.song, self.view.inviting, self.view.label = None, self.hovering, ""
        self.place.setText("" if burning else self._place_line())
        self.place.setVisible(bool(self.place.text()))
        {Step.CHOOSE: self._show_choose, Step.DISC: self._show_disc, Step.BURN: self._show_burn}[
            step
        ]()
        for label in (self.more, self.source):
            label.setVisible(bool(label.text()))
        self._arrange(animate)
        self.view.update()
        self._announce(self.headline.text())

    def _show_choose(self) -> None:
        words = self.words
        self.main.setText(words("choose.button"))
        if self.hovering:
            key, values = "choose.drop", {}
        elif self.reading:
            key, values = "choose.reading", {}
        elif self.trouble:
            key, values = f"folder.{self.trouble.trouble.value}", {"name": self.trouble.name}
        else:
            key, values = "choose.title", {}
        self.headline.setText(words(key))
        hints = {"choose.title": "choose.hint", "choose.drop": "choose.hint"}
        self.hint.setText(words(hints.get(key, f"{key}.hint"), **values))
        self.view.setAccessibleName(words("disc.blank"))

    def _show_disc(self) -> None:
        words, disc = self.words, self.disc
        count = words.count("songs", len(disc.chosen))
        used = self._minutes(disc.seconds)
        if disc.excess:
            unit, n = (
                ("minutes", round(disc.excess / 60))
                if disc.excess >= 60
                else (
                    "seconds",
                    max(1, round(disc.excess)),
                )
            )
            self.headline.setText(words.count(f"fit.{unit}", n))
            self.hint.setText(words("fit.no.hint"))
            self.more.setText(words("fit.yes.hint", songs=count, used=used))
            set_tone(self.headline, "warn")
        elif disc.chosen:
            self.headline.setText(words("fit.yes"))
            self.hint.setText(words("fit.yes.hint", songs=count, used=used))
        else:
            self.headline.setText(words("fit.none"))
            self.hint.setText(words("fit.none.hint"))
        self.source.setText(self._source_line() if disc.chosen else "")
        self.title.setAccessibleName(words("disc.title"))
        self.title.setPlaceholderText(words("disc.title"))
        self.artist.setAccessibleName(words("disc.artist"))
        self.artist.setPlaceholderText(words("disc.artist"))
        self.cd_title.refresh(words, cdtext.disc_title(disc), disc.cd_title)
        artist = cdtext.artist(disc, disc.artist) if disc.artist.strip() else None
        self.cd_artist.refresh(words, artist, disc.cd_artists.get(disc.artist, ""))
        self.names.setText(words("disc.names"))
        notice, names = self._notice()
        self.notice.setText(notice)
        self.notice.setVisible(bool(notice))
        self.review.setText(words("cd.review"))
        self.review.setVisible(names)
        self.burn.setAccessibleDescription(notice)
        self.other.setText(words("disc.other"))
        self.burn.setText(words("disc.burn"))
        self.burn.setEnabled(disc.ready)
        self.view.setAccessibleName(words("disc.used", used=used))

    def _show_burn(self) -> None:
        words, disc, progress = self.words, self.disc, self.progress
        stage, total = progress.stage, len(disc.chosen)
        if stage is Stage.BURNING:
            number = self._song_at(self.burnt * disc.seconds)
            self.headline.setText(self._song_name(number))
            self.hint.setText(words("burn.song", n=number, total=total))
            minutes = round(self.pace.left / 60)
            left = words.count("burn.left", minutes) if minutes else words("burn.left.less")
            self.more.setText(left)
            self.view.song = number - 1
            self.view.label = f"{int(self.burnt * 100)}%"
        elif stage is Stage.PREPARING:
            name = self._song_name(progress.song)
            self.headline.setText(words("burn.preparing"))
            self.hint.setText(words("burn.prepare_song", n=progress.song, total=total, name=name))
        else:
            problem = progress.problem
            key = f"problem.{problem.value}" if problem else f"burn.{stage.value}"
            self.headline.setText(words(key))
            songs = words.count("songs", total)
            self.hint.setText(words(f"{key}.hint", songs=songs, name=short(progress.name)))
            self.more.setText(" ".join(words(f"note.{note.value}") for note in progress.notes))
        if stage is Stage.FAILED:
            set_tone(self.headline, "warn")
        main = {Stage.FAILED: "burn.retry", Stage.ASKING: "burn.anyway"}
        self.main.setText(words(main.get(stage, "burn.again")))
        back = {Stage.FAILED: "burn.back", Stage.READY: "burn.new"}
        self.side.setText(words(back.get(stage, "burn.stop")))
        self.view.setAccessibleName(
            words("disc.burned", percent=int(self.burnt * 100))
            if self.burnt
            else words("disc.blank")
        )

    def _notice(self) -> tuple[str, bool]:
        """What the CD will say differently, and whether there are names to look at."""
        words, disc = self.words, self.disc
        if not disc.chosen:
            return "", False
        written, missing, long = cdtext.told(disc, self.songs.various)
        names = [self.cd_title, self.cd_artist, *self.songs.cd_names()]
        said = [words("cd.why")] if any(not name.isHidden() for name in names) else []
        if missing:
            some = words.each(missing) if len(missing) < 4 else f"{', '.join(missing[:3])}..."
            said.append(words.count("cd.missing", len(missing), names=some))
        if written:
            said.append(words.count("cd.written", len(written)))
        if long:
            said.append(words.count("cd.long", len(long)))
        told = bool(written or missing or long)
        return " ".join(said) if told else "", told

    def _place_line(self) -> str:
        """The burner and its disc, in one line. Empty until something is known."""
        words, seen = self.words, self.seen
        if not seen:
            return ""
        key = f"seen.{seen.kind.value}"
        if seen.kind is Kind.READY:
            return words(key if seen.maker else f"{key}.nameless", name=seen.maker)
        line = words(key, minutes=round(seen.frames / 4500))
        if seen.kind is Kind.BLANK and self.disc and self.step is Step.DISC:
            needed = self.disc.seconds * 75
            if seen.frames < needed:
                line = f"{line}. {words('seen.small', minutes=ceil(needed / 4500))}"
        return line

    def _source_line(self) -> str:
        """What the disc will hold, without judging anybody's files."""
        sources = [track.source for track in self.disc.chosen]
        kinds = sorted({source.name for source in sources if not source.lossless})
        if kinds:
            mixed = any(source.lossless for source in sources)
            key = "source.mixed" if mixed else "source.lossy"
            return self.words(key, kinds=self.words.each(kinds))
        exact = all(source.exact for source in sources)
        return self.words("source.exact" if exact else "source.lossless")

    def _song_at(self, seconds: float) -> int:
        ends = self.disc.bounds()[1:]
        return next((n for n, end in enumerate(ends, 1) if seconds < end), len(ends))

    def _song_name(self, number: int) -> str:
        name = self.disc.chosen[number - 1].title.strip()
        return short(name) or self.words("burn.unnamed", n=number)

    @staticmethod
    def _minutes(seconds: float) -> int:
        return max(1, round(seconds / 60)) if seconds else 0

    def _announce(self, text: str) -> None:
        if text != self._announced:
            self._announced = text
            self._say(f"{text}. {self.hint.text()}")

    def _say(self, text: str) -> None:
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, text))

    # Placing

    def _arrange(self, animate: bool = False) -> None:
        width, height, header = self.width(), self.height(), scaled(64)
        if self.strip:
            strip = scaled(STRIP)
            height -= strip
            self.strip.setGeometry(0, height, width, strip)
        bottom = height
        self.view.setGeometry(0, 0, width, height)
        x = MARGIN
        for label in self.steps:
            label.adjustSize()
            label.move(x, (header - label.height()) // 2)
            x += label.width() + 28
        self.language.adjustSize()
        self.language.move(
            width - MARGIN + 14 - self.language.width(), (header - self.language.height()) // 2
        )

        split = self.step is Step.DISC or (self.step is Step.BURN and self.details_open)
        widest = min(height - header - scaled(WORDS_HEIGHT) - 34, 560)
        if split:
            widest = min(widest, width * 0.40)
        words_width = round(
            max(widest + 40, width * 0.36) if split else min(scaled(600), width - 80)
        )
        words_width = min(words_width, width - 2 * MARGIN)
        needed, usual = self._words_height(words_width), scaled(WORDS_HEIGHT)
        if not self.place.isHidden():
            self.place.setContentsMargins(*[balance(self.place, words_width), 0] * 2)
            low = self.place.heightForWidth(words_width)
            needed += low + 22
            usual += max(0, low - scaled(18))  # one line fits in the usual height
        # The disc keeps its place while the sentences change, if there is room for that.
        free = height - header - 34
        needed = max(needed, min(usual, free - SMALLEST_DISC))
        middle = header + 4 + (free - needed) / 2
        room = max(min(widest, free - needed), 0)
        centre = MARGIN + (words_width - 40) / 2 + 10 if split else width / 2
        # The disc comes a little closer when the burner lets it go.
        size = room if self.view.checked else room * 0.96
        self.view.put((centre, middle, size), animate)
        self.saying.setGeometry(
            round(centre - words_width / 2), round(middle + room / 2 + 30), words_width, needed
        )
        if not self.place.isHidden():
            self.place.setGeometry(
                *(round(centre - words_width / 2), bottom - 14 - low, words_width, low)
            )
        right = round(centre + words_width / 2 + 28)
        beside = (right, header + 4, width - right - MARGIN, bottom - header - 28)
        self.sleeve.setGeometry(*beside)
        self.details_button.adjustSize()
        self.details_button.move(
            width - MARGIN + 14 - self.details_button.width(),
            bottom - 14 - self.details_button.height(),
        )
        self.details.setGeometry(*beside[:3], beside[3] - self.details_button.height() - 6)

    def _words_height(self, width: int) -> int:
        for label in self._sentences():
            label.setMaximumWidth(width)
            label.setContentsMargins(*[balance(label, width), 0] * 2)
        # Two buttons that do not fit side by side go one under the other.
        wide = sum(b.sizeHint().width() for b in (self.main, self.side) if not b.isHidden())
        way = QBoxLayout.Direction
        self.actions.setDirection(way.TopToBottom if wide + 8 > width else way.LeftToRight)
        column = self.saying.layout()
        column.invalidate()
        return column.totalHeightForWidth(width)

    def resizeEvent(self, _event) -> None:
        self._arrange()

    # Dropping a folder and closing

    @staticmethod
    def _dropped(event) -> Path | None:
        urls = event.mimeData().urls()
        path = Path(urls[0].toLocalFile()) if len(urls) == 1 and urls[0].isLocalFile() else None
        return path if path and path.is_dir() else None

    def dragEnterEvent(self, event) -> None:
        if not self.busy and self._dropped(event):
            event.acceptProposedAction()
            self.hovering = True
            self.refresh()

    def dragLeaveEvent(self, _event) -> None:
        self.hovering = False
        self.refresh()

    def dropEvent(self, event) -> None:
        folder = self._dropped(event)
        if folder:
            event.acceptProposedAction()
            self.open_folder(folder)

    def closeEvent(self, event) -> None:
        if self.busy and not self.progress.stage.can_stop:
            event.ignore()
            self._explain_staying()
            return
        if not self.burner.stop():  # the laser started a moment ago
            event.ignore()
            return
        self.burner.wait(3)
        event.accept()

    def _explain_staying(self) -> None:
        keys = {Stage.BURNING: "burn.stay", Stage.REHEARSING: "burn.stay.rehearsing"}
        reason = self.words(keys.get(self.progress.stage, "burn.stay.closing"))
        self.more.setText(reason)
        self.more.show()
        self._arrange()
        self._announced = ""
        self._say(reason)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self._arrange()
        # The person may come back from the Windows settings.
        elif event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            if follow_windows():
                self._dress()
                self.refresh()
        super().changeEvent(event)
