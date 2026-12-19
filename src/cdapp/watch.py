"""Notice the burner and the disc while the person chooses music. It only looks.

Windows tells which drives there are and whether a disc came or went, and neither makes the disc
work. Only a disc that was not there before is read, once, by cdrdao. The tray never moves.
"""

import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from . import cdrdao, plugged
from .hardware import DriveGone
from .programs import Cancelled, ProgramFailed, Runner, find

EMPTY_PAUSE, DISC_PAUSE = 2.0, 5.0  # seconds between looks, without and with a disc
TRIES = 3  # for a disc that is slow to be ready


class Kind(Enum):
    NOT_SEEN = "not_seen"  # Windows does not see a burner
    STUCK = "stuck"  # Windows sees it with a problem
    STUCK_USB = "stuck_usb"  # something on USB has a problem, perhaps the burner
    READS_ONLY = "reads_only"
    READY = "ready"  # no disc yet
    READING = "reading"
    BLANK = "blank"
    USED = "used"
    REWRITABLE = "rewritable"
    OTHER = "other"  # not a CD-R, or nobody can tell


@dataclass(frozen=True)
class Seen:
    kind: Kind
    maker: str = ""  # of the burner, when it says
    frames: int = 0  # room on a blank disc


@dataclass
class Place:
    """One burner, and what is in it."""

    maker: str
    count: int | None = None  # tells one disc from the next
    tries: int = 0
    disc: Seen | None = None


class Watch:
    """Looks until it is stopped. It must be stopped before anything else uses the burner."""

    def __init__(
        self,
        tell: Callable[[Seen], None],
        windows=plugged,
        writer: list[str] | None = None,
        pauses: tuple[float, float] = (EMPTY_PAUSE, DISC_PAUSE),
    ):
        self._tell, self._windows, self._pauses = tell, windows, pauses
        self._writer = writer or [path for path in [find("cdrdao")] if path]
        self._over = threading.Event()
        self._places: dict[str, Place | None] = {}  # None for a drive that only reads
        self._silent: set[str] = set()  # drives that did not answer the last time
        self._told: Seen | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._over.set()

    def join(self, seconds: float | None = None) -> None:
        self._thread.join(seconds)

    def _run(self) -> None:
        pause = 0.0
        while not self._over.wait(pause):
            try:
                seen = self.look()
            except Cancelled:
                return
            if seen:
                self._say(seen)
            pause = self._pauses[any(place and place.disc for place in self._places.values())]

    def _say(self, seen: Seen) -> None:
        if seen != self._told and not self._over.is_set():
            self._told = seen
            self._tell(seen)

    def look(self) -> Seen | None:
        """None when there is nothing new to say: a drive is starting, or a burn is going on."""
        if self._windows.cdrdao_at_work():
            return None
        letters = self._windows.letters()
        for gone in set(self._places) - set(letters):
            del self._places[gone]
        silent, self._silent = self._silent, set()
        for device in letters:
            if device not in self._places:
                try:
                    maker = self._windows.burner(device)
                except (OSError, DriveGone):
                    self._silent.add(device)
                    continue
                self._places[device] = None if maker is None else Place(maker)
        burners = {device: place for device, place in self._places.items() if place}
        if not burners and self._silent - silent:
            return None
        if not burners:
            return Seen(self._why_none(letters))
        for device, place in burners.items():
            try:
                self._look_inside(device, place)
            except (OSError, DriveGone):
                continue  # somebody else is using it, or it left; what was seen still counts
        if any(place.tries for place in burners.values()):
            return Seen(Kind.READING, next(iter(burners.values())).maker)
        discs = [place.disc for place in burners.values() if place.disc]
        ready = Seen(Kind.READY, next(iter(burners.values())).maker)
        return min(discs, key=lambda disc: disc.kind is not Kind.BLANK, default=ready)

    def _why_none(self, letters: list[str]) -> Kind:
        connected = self._windows.devices()
        if plugged.stuck_burner(connected) or self._silent:
            return Kind.STUCK
        if plugged.stuck_usb(connected):
            return Kind.STUCK_USB
        return Kind.READS_ONLY if letters else Kind.NOT_SEEN

    def _look_inside(self, device: str, place: Place) -> None:
        count = self._windows.disc_count(device)
        if count is None:
            place.count, place.disc, place.tries = None, None, 0
        elif count != place.count and self._writer:
            if not place.tries:
                self._say(Seen(Kind.READING, place.maker))
            place.tries += 1
            place.disc = self._read(device, place.maker)
            if place.disc or place.tries == TRIES:
                place.disc = place.disc or Seen(Kind.OTHER, place.maker)
                place.count, place.tries = count, 0

    def _read(self, device: str, maker: str) -> Seen | None:
        """One question to cdrdao. None while the disc is not ready."""
        with tempfile.TemporaryDirectory(prefix="cd-", ignore_cleanup_errors=True) as work:
            command = [*self._writer, "disk-info", "--device", device, "--driver", "generic-mmc"]
            try:
                text = Runner(Path(work), self._over).run(command, timeout=20)
            except ProgramFailed as error:
                return None if cdrdao.NOT_READY in error.output else Seen(Kind.OTHER, maker)
        found = cdrdao.blank(text)
        if not found:
            return Seen(Kind.OTHER, maker)
        if found.rewritable:
            return Seen(Kind.REWRITABLE, maker)
        if not found.blank:
            return Seen(Kind.USED, maker)
        if not found.maker or not found.frames:
            return Seen(Kind.OTHER, maker)
        return Seen(Kind.BLANK, maker, found.frames)
