"""A pretend burner to try the window. It never touches a drive; its clock runs faster."""

from collections.abc import Iterator
from enum import Enum

from PySide6.QtCore import QObject, QTimer, Signal

from .burning import Note, Problem, Progress, Stage
from .cdrdao import Drive, choose_speed
from .disc import Disc
from .engine import Choices
from .pace import Pace
from .watch import Kind, Seen

TICK = 50  # milliseconds
SPEEDS = [10, 16, 24]
DRIVES = (
    Drive("E:", "ASUS SDRW-08U7M-U", 24, True, True),
    Drive("F:", "HL-DT-ST BD-RE BU40N", 24, True, True),
)

Event = tuple[float, Progress, str]  # seconds after the previous one, progress, technical line


class Scene(Enum):
    """Something to try that is not a problem."""

    TWO_BURNERS = "two_burners"
    UNPROTECTED = "unprotected"
    NO_NAMES = "no_names"


Outcome = Problem | Scene | None
P = Problem
AT_START = (P.MISSING, P.SHORT_SONG)
AT_DRIVE = (P.NO_BURNER, P.NO_ANSWER)
AT_DISC = (P.NOT_BLANK, P.REWRITABLE, P.NOT_CDR, P.SMALL_DISC)
AT_MUSIC = (P.NO_ROOM, P.DISK_FULL, P.SONG, P.PREPARE)
AT_CHECK = (P.VERIFY, P.MISMATCH)


MAKER, ROOM = "ASUS", 359_849


def in_the_burner(outcome: Outcome) -> Seen:
    """What the watch would see before a burn that ends like this."""
    kinds = {
        P.NO_BURNER: Kind.NOT_SEEN,
        P.NO_ANSWER: Kind.STUCK,
        P.NOT_BLANK: Kind.USED,
        P.REWRITABLE: Kind.REWRITABLE,
        P.NOT_CDR: Kind.OTHER,
    }
    if outcome in kinds:
        return Seen(kinds[outcome], MAKER)
    return Seen(Kind.BLANK, MAKER, 40 * 4500 if outcome is P.SMALL_DISC else ROOM)


def whole_job(disc: Disc, outcome: Outcome, choices: Choices) -> Iterator[Event]:
    def fail(seconds: float) -> Event:
        about = "6" if outcome is P.NO_ROOM else disc.chosen[0].title
        failed = Progress(Stage.FAILED, problem=outcome, name=about)
        return seconds, failed, f"simulated problem: {outcome.value}"

    yield 0, Progress(Stage.FINDING), "cdrdao scanbus"
    if outcome in AT_START + AT_DRIVE:
        yield fail(10)
        return
    if outcome is Scene.TWO_BURNERS:
        yield 8, Progress(Stage.CHOOSING, drives=DRIVES), ""
    yield 8, Progress(Stage.WAITING), "cdrdao disk-info: unit not ready, still trying"
    yield 24, Progress(Stage.CHECKING), "cdrdao disk-info: CD-R"
    if outcome in AT_DISC:
        yield fail(12)
        return
    if outcome is Scene.UNPROTECTED:
        yield 8, Progress(Stage.ASKING), ""
    yield 12, Progress(Stage.PREPARING, song=1), "ffmpeg: one 44100 Hz, 16-bit, stereo master"
    if outcome in AT_MUSIC:
        yield fail(3)
        return
    for song in range(2, len(disc.chosen) + 1):
        yield 3, Progress(Stage.PREPARING, song=song), ""
    rehearse = choices.rehearse or outcome is P.REHEARSAL
    speed = choices.speed or choose_speed(SPEEDS)
    whole = Pace(disc.seconds, speed).total
    if rehearse:
        yield 3, Progress(Stage.REHEARSING, speed=speed), f"cdrdao simulate --speed {speed}"
        if outcome is P.REHEARSAL:
            yield fail(whole / 2)
            return
        yield whole, Progress(Stage.RELOADING), "cdrdao unlock --eject"
    if outcome is P.CHANGED:
        yield fail(12)
        return
    yield 3, Progress(Stage.BURNING, speed=speed), f"cdrdao write --speed {speed} -n disc.toc"
    if outcome is P.REFUSED:
        yield fail(2)
        return
    # As in a real burn: nothing is sent at first, then it goes steadily, then the disc is closed.
    yield whole * 0.15, Progress(Stage.BURNING, speed=speed), ""
    for step in range(1, 101):
        if outcome is P.WRITE and step == 55:
            yield fail(2)
            return
        yield whole * 0.007, Progress(Stage.BURNING, sent=step / 100, speed=speed), ""
    yield whole * 0.15, Progress(Stage.VERIFYING), "reading the table of contents"
    if outcome in AT_CHECK:
        yield fail(20)
        return
    yield 20, Progress(Stage.EJECTING), "cdrdao unlock --eject"
    notes = (Note.NO_NAMES,) if outcome is Scene.NO_NAMES else ()
    yield 12, Progress(Stage.READY, notes=notes), "track starts and lead-out match"


class SimulatedBurner(QObject):
    progress = Signal(object)
    printed = Signal(str)
    speeds = Signal(list, object)
    seen = Signal(object)
    faster = 8  # simulated seconds in one second
    record = None  # nothing happened that is worth keeping

    def __init__(self, parent=None):
        super().__init__(parent)
        self.outcome: Outcome = None
        self.choices = Choices()
        self._asking = False
        self._timer = QTimer(self, interval=TICK)
        self._timer.timeout.connect(self.advance)

    def watch(self) -> None:
        """A burner is there at once, and somebody puts a disc in it soon."""
        self.seen.emit(Seen(Kind.READY, MAKER))
        QTimer.singleShot(3000, self, lambda: self.seen.emit(in_the_burner(self.outcome)))

    def pretend(self, outcome: Outcome) -> None:
        self.outcome = outcome
        self.seen.emit(in_the_burner(outcome))

    def start(self, disc: Disc) -> None:
        self._script = whole_job(disc, self.outcome, self.choices)
        self._clock = self._due = 0.0
        self._asking = False
        self._read()
        self._timer.start()
        self.advance()

    def stop(self) -> bool:
        self._timer.stop()
        return True

    def wait(self, _seconds: float) -> None:
        pass

    def answer(self, _stage: Stage, _value) -> None:
        if self._asking:
            self._asking, self._due = False, self._clock
            self._read()

    def advance(self) -> None:
        if self._asking:
            return
        self._clock += TICK / 1000 * self.faster
        while self._next and self._due <= self._clock and not self._asking:
            _, progress, line = self._next
            self._asking = progress.stage.asks
            if not self._asking:
                self._read()
            if line:
                self.printed.emit(line)
            self.progress.emit(progress)
            if progress.stage is Stage.CHECKING:
                self.speeds.emit(SPEEDS, choose_speed(SPEEDS))
        if not self._next:
            self._timer.stop()

    def _read(self) -> None:
        self._next = next(self._script, None)
        if self._next:
            self._due += self._next[0]
