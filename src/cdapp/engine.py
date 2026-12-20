"""The whole job, from finding the burner to opening the tray. It knows nothing about windows.

A disc is used up the moment the laser starts. So everything that can be checked is checked
before, the last look at the disc comes right before writing, and a burn is never repeated.
"""

import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from math import ceil
from pathlib import Path

from . import audio, cdrdao, cdtext, hardware
from .burning import Note, Problem, Progress, Stage
from .cdrdao import Blank, Drive
from .disc import SHORTEST, Disc
from .programs import Cancelled, ProgramFailed, Runner, find
from .record import Record, usual_folder

USUAL, RAW = "generic-mmc", "generic-mmc-raw"
LOOK_ANYWAY = 20.0  # seconds between looks with cdrdao while Windows sees no disc


class Failed(Exception):
    def __init__(self, problem: Problem, name: str = ""):
        super().__init__(problem.value)
        self.problem, self.name = problem, name


@dataclass
class Tools:
    ffmpeg: str
    cdrdao: list[str]

    @classmethod
    def found(cls) -> "Tools | None":
        ffmpeg, writer = find("ffmpeg"), find("cdrdao")
        return cls(ffmpeg, [writer]) if ffmpeg and writer else None


@dataclass
class Choices:
    """What the person can change until the laser starts."""

    speed: int | None = None  # None lets the program choose
    rehearse: bool = False


@dataclass
class Listener:
    progress: Callable[[Progress], None]
    line: Callable[[str], None]  # technical details
    speeds: Callable[[list[int], int | None], None]  # offered, and the one the program chose
    ask: Callable[[Progress], object]  # show a question and return the answer, None to cancel


@dataclass
class Job:
    disc: Disc
    tell: Listener
    choices: Choices
    tools: Tools | None = None
    drive_api: object = hardware
    pause: float = 1.0  # seconds between looks for a disc
    cancelled: threading.Event = field(default_factory=threading.Event)
    records: Path = field(default_factory=usual_folder)

    def __post_init__(self):
        self._gate = threading.Lock()
        self._laser = False
        self._driver = USUAL
        self._notes: list[Note] = []
        self._told: Stage | None = None
        self.record = Record(self.records)

    def cancel(self) -> bool:
        """False when it is too late: the laser is working."""
        with self._gate:
            if self._laser:
                return False
            self.cancelled.set()
            return True

    def run(self) -> None:
        """Ends with READY or FAILED, unless it was cancelled."""
        work = Path(tempfile.mkdtemp(prefix="cd-"))
        self.runner = Runner(work, self.cancelled)
        try:
            with hardware.awake():
                self._run()
        except Cancelled:
            self.record.line("cancelled before writing")
        except Failed as failure:
            self._fail(failure.problem, failure.name)
        except Exception as error:
            self._line(f"{type(error).__name__}: {error}")
            self._fail(Problem.WRITE if self._laser else Problem.PREPARE)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _line(self, text: str) -> None:
        """A technical detail, on the screen and in the record, without the person's folders."""
        for folder in (str(self.runner.work), str(Path.home())):
            for written in (folder, folder.replace("\\", "\\\\")):
                text = text.replace(written, "~")
        self.tell.line(text)
        self.record.line(text)

    def _fail(self, problem: Problem, name: str = "") -> None:
        self.record.line(f"failed: {problem.value}")
        self.tell.progress(Progress(Stage.FAILED, problem=problem, name=name))

    def _run(self) -> None:
        self._say(Stage.FINDING)
        self.tools = self.tools or Tools.found()
        if not self.tools:
            raise Failed(Problem.MISSING)
        for track in self.disc.chosen:
            if track.seconds < SHORTEST:
                raise Failed(Problem.SHORT_SONG, track.title)
        self.drive = self._find_drive()
        disc_in = self._wait_for_disc(Stage.WAITING, ceil(self.disc.seconds * 75))
        self._offer_speeds()
        if not self.drive.protected and not self.tell.ask(Progress(Stage.ASKING)):
            raise Cancelled
        master = self._prepare()
        self._check_room(disc_in, master.frames)
        if self.choices.rehearse:
            disc_in = self._rehearse(master, disc_in)
        # Writing to a disc that is not blank would make cdrdao open the tray by itself.
        if self._look() != disc_in:
            raise Failed(Problem.CHANGED)
        self._burn(master)
        self._verify(master)
        self._say(Stage.EJECTING)
        self._eject()
        self._say(Stage.READY, notes=tuple(self._notes))

    def _say(self, stage: Stage, **details) -> None:
        if self.cancelled.is_set():
            raise Cancelled
        if stage is not self._told:
            self._told = stage
            self.record.line(f"[{stage.value}]")
        self.tell.progress(Progress(stage, **details))

    # The drive and the disc

    def _cdrdao(self, verb: str, *more: str, **options) -> str:
        arguments = [verb, *more]
        if verb != "scanbus":
            arguments[1:1] = ["--device", self.drive.device, "--driver", self._driver]
        self._line(" ".join(["cdrdao", *arguments]))
        command = [*self.tools.cdrdao, *arguments]
        return self.runner.run(command, record=self.record.path, **options)

    def _find_drive(self) -> Drive:
        try:
            seen = cdrdao.devices(self._cdrdao("scanbus", timeout=30))
        except ProgramFailed:
            seen = []
        writers, silent = [], False
        for self.drive in seen:
            try:
                known = cdrdao.drive(self.drive, self._cdrdao("drive-info", timeout=30))
            except ProgramFailed:
                silent = True
                continue
            self._line(
                f"{known.device} {known.name}: writes at up to {known.speed}x, "
                f"protection {'yes' if known.protected else 'no'}, "
                f"names {'yes' if known.names else 'no'}"
            )
            if known.speed:
                writers.append(known)
        if not writers:
            raise Failed(Problem.NO_ANSWER if silent else Problem.NO_BURNER)
        if len(writers) == 1:
            return writers[0]
        chosen = self.tell.ask(Progress(Stage.CHOOSING, drives=tuple(writers)))
        if not chosen:
            raise Cancelled
        return chosen

    def _wait_for_disc(self, stage: Stage, frames: int) -> Blank:
        self._say(stage)
        looked = time.monotonic()
        while True:
            if self._windows_sees_a_disc() or time.monotonic() - looked > LOOK_ANYWAY:
                looked = time.monotonic()
                disc_in = self._look()
                if disc_in:
                    break
            if self.cancelled.wait(self.pause):
                raise Cancelled
        self._say(Stage.CHECKING)
        if disc_in.rewritable:
            raise Failed(Problem.REWRITABLE)
        if not disc_in.blank:
            raise Failed(Problem.NOT_BLANK)
        if not disc_in.maker or not disc_in.frames:
            raise Failed(Problem.NOT_CDR)
        self._check_room(disc_in, frames)
        return disc_in

    def _windows_sees_a_disc(self) -> bool:
        try:
            return self.drive_api.has_disc(self.drive.device)
        except hardware.DriveGone:
            raise Failed(Problem.NO_BURNER) from None

    def _look(self) -> Blank | None:
        """What is in the drive, or None while it is empty or still spinning up."""
        try:
            info = self._cdrdao("disk-info", timeout=20)
        except ProgramFailed as error:
            if cdrdao.NOT_READY in error.output:
                return None
            self._windows_sees_a_disc()  # or the burner was unplugged
            self.tell.line(error.output.strip()[-400:])
            raise Failed(Problem.NOT_CDR) from error
        found = cdrdao.blank(info)
        if not found:
            raise Failed(Problem.NOT_CDR)
        self._line(
            f"disc: {found.maker or 'maker unknown'}, {'blank' if found.blank else 'not blank'}, "
            f"room for {audio.msf(found.frames)}"
        )
        return found

    @staticmethod
    def _check_room(disc_in: Blank, frames: int) -> None:
        if frames > disc_in.frames:
            raise Failed(Problem.SMALL_DISC)

    def _offer_speeds(self) -> None:
        offered = self.drive_api.write_speeds(self.drive.device)
        self.automatic = cdrdao.choose_speed(offered)
        if self.choices.speed not in offered:
            self.choices.speed = None  # it was chosen for another disc
        self._line(f"speeds for this disc: {offered or 'not told'}")
        self.tell.speeds(offered, self.automatic)

    # The music

    def _prepare(self) -> audio.Master:
        needed = audio.room_needed(self.disc) + (200 << 20)
        if shutil.disk_usage(self.runner.work).free < needed:
            raise Failed(Problem.NO_ROOM, str(ceil(needed / 1e9)))
        if not self.drive.names:
            self._notes.append(Note.NO_NAMES)
        else:
            self.record.keep_names(cdtext.all_names(self.disc))
        try:
            master = audio.prepare(
                self.disc,
                self.tools.ffmpeg,
                self.runner,
                lambda song: self._say(Stage.PREPARING, song=song),
                self._line,
                self.drive.names,
            )
            self._line(f"master: {len(master.starts)} songs, {audio.msf(master.frames)}")
            # cdrdao reads all of it once, so a mistake in the layout cannot reach the disc.
            self._line(f"cdrdao read-test {master.layout}")
            command = [*self.tools.cdrdao, "read-test", master.layout]
            self.runner.run(command, record=self.record.path)
        except audio.BadSong as error:
            self._line(str(error))
            raise Failed(Problem.SONG, error.track.title) from error
        except audio.DiskFull as error:
            self._line(str(error))
            raise Failed(Problem.DISK_FULL, error.track.title) from error
        except ProgramFailed as error:
            self._line(error.output.strip()[-400:])
            raise Failed(Problem.PREPARE) from error
        return master

    # The laser

    def _write(self, verb: str, master: audio.Master, stage: Stage) -> None:
        speed = self.choices.speed or self.automatic
        self._say(stage, speed=speed)
        started, reached = time.monotonic(), {}

        def line(text: str) -> None:
            share = cdrdao.sent(text)
            if share is not None:
                reached.setdefault(int(share * 10) * 10, round(time.monotonic() - started))
                self.tell.progress(Progress(stage, sent=share, speed=speed))
            elif not text.startswith("Wrote"):
                self.tell.line(text)  # cdrdao put it in the record itself

        arguments = ["--speed", str(speed)] if speed else []
        arguments += ["--buffer-under-run-protection", "1", "-n", master.layout]
        try:
            self._cdrdao(verb, *arguments, on_line=line, must_finish=True)
        except ProgramFailed as error:
            if self._driver == RAW or not cdrdao.wants_raw_driver(error.output):
                raise
            self._line("refused before the laser started; trying the burner's other way")
            self._driver = RAW
            self._cdrdao(verb, *arguments, on_line=line, must_finish=True)
        finally:
            took = round(time.monotonic() - started)
            steps = ", ".join(f"{share}% at {at} s" for share, at in reached.items())
            self.record.line(f"{verb} took {took} s; sent {steps or 'nothing'}")

    def _rehearse(self, master: audio.Master, disc_in: Blank) -> Blank:
        try:
            self._write("simulate", master, Stage.REHEARSING)
        except ProgramFailed as error:
            raise Failed(Problem.REHEARSAL) from error
        # After a rehearsal the drive may take the disc for a used one until it comes out.
        self._eject()
        again = self._wait_for_disc(Stage.RELOADING, master.frames)
        if again != disc_in:
            raise Failed(Problem.CHANGED)
        return again

    def _burn(self, master: audio.Master) -> None:
        with self._gate:
            if self.cancelled.is_set():
                raise Cancelled
            self._laser = True
        try:
            self._write("write", master, Stage.BURNING)
        except ProgramFailed as error:
            used = cdrdao.touched(error.output)
            raise Failed(Problem.WRITE if used else Problem.REFUSED) from error

    def _verify(self, master: audio.Master) -> None:
        self._say(Stage.VERIFYING)
        try:
            after = cdrdao.blank(self._cdrdao("disk-info", timeout=60))
            if not after or after.blank:
                raise ValueError("the burner does not see a finished disc")
            starts, end = self.drive_api.read_toc(self.drive.device)
        except (ProgramFailed, OSError, ValueError, hardware.DriveGone) as error:
            self._line(f"check not finished: {str(error)[-300:]}")
            raise Failed(Problem.VERIFY) from error
        if (starts, end) != (master.starts, master.frames):
            self._line(f"sent {master.starts} {master.frames}, found {starts} {end}")
            raise Failed(Problem.MISMATCH)
        self._line(f"on the disc: {len(starts)} songs, {audio.msf(end)}, as sent")

    def _eject(self) -> None:
        try:
            self._cdrdao("unlock", "--eject", timeout=60, must_finish=True)
        except ProgramFailed as error:
            self.tell.line(error.output.strip()[-300:])
            if self._laser:
                self._notes.append(Note.TRAY)
