"""What a burner tells the window. The simulated and the real burner both speak this."""

from dataclasses import dataclass
from enum import Enum

from .cdrdao import Drive


class Stage(Enum):
    FINDING = "finding"
    CHOOSING = "choosing"  # waits for an answer: which of the drives
    WAITING = "waiting"
    CHECKING = "checking"
    ASKING = "asking"  # waits for an answer: burn without protection
    PREPARING = "preparing"
    REHEARSING = "rehearsing"
    RELOADING = "reloading"
    BURNING = "burning"
    VERIFYING = "verifying"
    EJECTING = "ejecting"
    READY = "ready"
    FAILED = "failed"

    @property
    def can_stop(self) -> bool:
        """While the laser is not working, stopping costs nothing."""
        return self not in (
            Stage.REHEARSING,
            Stage.BURNING,
            Stage.VERIFYING,
            Stage.EJECTING,
            Stage.READY,
            Stage.FAILED,
        )

    @property
    def asks(self) -> bool:
        return self in (Stage.CHOOSING, Stage.ASKING)

    @property
    def over(self) -> bool:
        return self in (Stage.READY, Stage.FAILED)


class Problem(Enum):
    MISSING = "missing"
    NO_BURNER = "no_burner"
    NO_ANSWER = "no_answer"
    NOT_BLANK = "not_blank"
    REWRITABLE = "rewritable"
    NOT_CDR = "not_cdr"
    SMALL_DISC = "small_disc"
    CHANGED = "changed"
    SONG = "song"
    SHORT_SONG = "short_song"
    NO_ROOM = "no_room"
    DISK_FULL = "disk_full"
    PREPARE = "prepare"
    REFUSED = "refused"
    REHEARSAL = "rehearsal"
    WRITE = "write"
    VERIFY = "verify"
    MISMATCH = "mismatch"


class Note(Enum):
    """Something worth knowing about a burn that went well."""

    NO_NAMES = "no_names"
    TRAY = "tray"


@dataclass(frozen=True)
class Progress:
    stage: Stage
    song: int = 0  # position of the song being prepared, from 1
    sent: float = 0.0  # fraction of the music sent to the burner, while burning
    speed: int | None = None  # while the laser works; None if the burner chose it
    problem: Problem | None = None
    name: str = ""  # the song with a problem, or the gigabytes that are missing
    drives: tuple[Drive, ...] = ()  # to choose from
    notes: tuple[Note, ...] = ()
