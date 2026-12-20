"""The engine against what a real ASUS SDRW-08U7M-U said to cdrdao 1.2.6.

`fixtures` holds its recorded output. Nobody has recorded a burn that breaks halfway, so those
outputs are put together here from the recorded beginning and the messages in cdrdao's source.
"""

import json
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import pytest
from test_folder import needs_tools

from cdapp import cdtext, hardware, programs, readback
from cdapp.burning import Note, Problem, Stage
from cdapp.disc import Disc
from cdapp.engine import Choices, Job, Listener, Tools
from cdapp.folder import read_folder
from cdapp.programs import find

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = Path(__file__).parent / "fake_cdrdao.py"
SPEEDS = [10, 16, 24]
LASER_OFF = "ERROR: Cannot setup write parameters for session-at-once mode.\nERROR: "


def recorded(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_bytes().decode()


SCAN, DRIVE, BLANK, USED = map(recorded, ("scanbus", "drive-info", "blank", "used"))
WRITE, NOT_READY = recorded("write"), recorded("not-ready")
HEADER = WRITE[: WRITE.index("Starting write")]
REFUSED = HEADER + LASER_OFF + "Please try to use the 'generic-mmc-raw' driver.\n"
BROKEN = WRITE[: WRITE.index("Writing track 06")] + "ERROR: Write data failed.\n"
GOOD = {
    "scanbus": [[0, SCAN]],
    "drive-info": [[0, DRIVE]],
    "disk-info": [[0, BLANK], [0, BLANK], [0, USED]],
    "read-test": [[0, ""]],
    "simulate": [[0, WRITE]],
    "write": [[0, WRITE]],
    "unlock": [[0, recorded("eject")]],
}


class Windows:
    """What Windows would say about the drive. The disc holds what the fake cdrdao was given."""

    def __init__(self, folder: Path):
        self.folder, self.discs, self.speeds, self.wrong = folder, [True], SPEEDS, 0

    def has_disc(self, _device):
        now = self.discs.pop(0) if len(self.discs) > 1 else self.discs[0]
        if now is None:
            raise hardware.DriveGone
        return now

    def write_speeds(self, _device):
        return self.speeds

    def read_toc(self, _device):
        layout = (self.folder / "disc.toc").read_text()
        starts = [
            int(m) * 4500 + int(s) * 75 + int(f)
            for m, s, f in re.findall(r'FILE "master.wav" (\d+):(\d+):(\d+)', layout)
        ]
        with wave.open(str(self.folder / "master.wav")) as master:
            end, rest = divmod(master.getnframes(), 588)
        assert not rest
        return starts, end + self.wrong


class Bench:
    """One job with everything around it pretended, and everything it said kept."""

    def __init__(self, folder: Path, disc: Disc):
        self.folder, self.windows = folder, Windows(folder)
        self.script = json.loads(json.dumps(GOOD))
        self.progress, self.lines, self.offered, self.answers = [], [], [], {}
        self.records = folder / "records"
        fake = [sys._base_executable, "-I", "-S", str(FAKE), str(folder)]
        tell = Listener(
            self.hear, self.lines.append, lambda *each: self.offered.append(each), self.answer
        )
        tools = Tools(find("ffmpeg") or "", fake)
        self.job = Job(disc, tell, Choices(), tools, self.windows, 0.01, records=self.records)
        self.react = lambda progress: None

    def hear(self, progress):
        self.progress.append(progress)
        self.react(progress)

    def answer(self, progress):
        self.progress.append(progress)
        return self.answers.get(progress.stage, lambda _: None)(progress)

    def save_script(self) -> None:
        (self.folder / "script.json").write_text(json.dumps(self.script), encoding="utf-8")

    def run(self) -> "Bench":
        self.save_script()
        self.job.run()
        return self

    @property
    def calls(self):
        path = self.folder / "calls.json"
        return json.loads(path.read_text()) if path.exists() else []

    @property
    def verbs(self):
        return [call[0] for call in self.calls]

    @property
    def stages(self):
        told = [each.stage for each in self.progress]
        return [s for i, s in enumerate(told) if not i or told[i - 1] is not s]

    @property
    def end(self):
        return self.progress[-1]


@pytest.fixture
def bench(tmp_path, music):
    return Bench(tmp_path, read_folder(music))


pytestmark = needs_tools


def test_a_good_burn_from_beginning_to_end(bench):
    bench.run()
    assert bench.stages == [
        Stage.FINDING,
        Stage.WAITING,
        Stage.CHECKING,
        Stage.PREPARING,
        Stage.BURNING,
        Stage.VERIFYING,
        Stage.EJECTING,
        Stage.READY,
    ]
    assert bench.end.notes == ()
    sent = [each.sent for each in bench.progress if each.stage is Stage.BURNING]
    assert sent == sorted(sent)
    assert sent[-1] == 1
    assert bench.verbs == [
        *("scanbus", "drive-info", "disk-info", "read-test", "disk-info"),
        *("write", "disk-info", "unlock"),
    ]
    write = bench.calls[5]
    assert "--simulate" not in write
    assert write[write.index("--speed") + 1] == "16"
    assert write[write.index("--buffer-under-run-protection") + 1] == "1"
    assert bench.offered == [([10, 16, 24], 16)]


def test_nothing_is_left_behind(bench):
    bench.run()
    assert not bench.job.runner.work.exists()


def test_a_chosen_speed_is_used(bench):
    bench.job.choices.speed = 24
    write = bench.run().calls[5]
    assert write[write.index("--speed") + 1] == "24"
    assert bench.progress[-4].speed == 24


def test_a_burner_that_tells_no_speeds_decides_by_itself(bench):
    bench.windows.speeds = []
    bench.run()
    assert "--speed" not in bench.calls[5]
    assert bench.end.stage is Stage.READY


def test_it_waits_for_a_disc(bench):
    bench.windows.discs = [False, False, True]
    bench.script["disk-info"].insert(0, [1, NOT_READY])  # still spinning up
    bench.run()
    assert bench.end.stage is Stage.READY
    assert bench.verbs.count("disk-info") == 4


@pytest.mark.parametrize(
    ("info", "problem"),
    [
        (USED, Problem.NOT_BLANK),
        (BLANK.replace("CD-RW                : no", "CD-RW                : yes"), "rewritable"),
        (BLANK.replace("Ritek Co.", "n/a"), Problem.NOT_CDR),
        (HEADER, Problem.NOT_CDR),
        (BLANK.replace("359845 blocks", "500 blocks"), Problem.SMALL_DISC),
    ],
    ids=["used", "rewritable", "no maker", "no answer about it", "small"],
)
def test_the_wrong_disc_is_never_written(bench, info, problem):
    bench.script["disk-info"] = [[0, info]]
    bench.run()
    assert bench.end.problem is Problem(problem)
    assert bench.verbs == ["scanbus", "drive-info", "disk-info"]


def test_a_disc_changed_while_preparing_is_not_written(bench):
    bench.script["disk-info"] = [[0, BLANK], [0, USED]]
    bench.run()
    assert bench.end.problem is Problem.CHANGED
    assert "write" not in bench.verbs


def test_an_interrupted_burn_is_not_repeated(bench):
    bench.script["write"] = [[1, BROKEN]]
    bench.run()
    assert bench.end.problem is Problem.WRITE
    assert bench.verbs.count("write") == 1
    assert bench.verbs[-1] == "write"


def test_a_refusal_before_the_laser_tries_the_other_driver_once(bench):
    bench.script["write"] = [[1, REFUSED], [0, WRITE]]
    bench.run()
    drivers = [c[c.index("--driver") + 1] for c in bench.calls if c[0] == "write"]
    assert drivers == ["generic-mmc", "generic-mmc-raw"]
    assert bench.end.stage is Stage.READY


def test_a_refusal_by_both_drivers_leaves_the_disc_blank(bench):
    bench.script["write"] = [[1, REFUSED]]
    bench.run()
    assert bench.end.problem is Problem.REFUSED
    assert bench.verbs.count("write") == 2


def test_a_burn_that_started_never_gets_the_other_driver(bench):
    bench.script["write"] = [[1, BROKEN + REFUSED]]
    bench.run()
    assert bench.end.problem is Problem.WRITE
    assert bench.verbs.count("write") == 1


def test_a_disc_that_differs_is_reported(bench):
    bench.windows.wrong = 75
    assert bench.run().end.problem is Problem.MISMATCH


def test_a_check_that_cannot_read_the_disc_is_reported(bench):
    def fail(_device):
        raise OSError("not readable")

    bench.windows.read_toc = fail
    assert bench.run().end.problem is Problem.VERIFY


def test_a_tray_that_stays_closed_does_not_spoil_a_good_disc(bench):
    bench.script["unlock"] = [[1, "ERROR: Cannot eject"]]
    bench.run()
    assert (bench.end.stage, bench.end.notes) == (Stage.READY, (Note.TRAY,))


def test_no_burner(bench):
    bench.script["scanbus"] = [[0, "\n"]]
    assert bench.run().end.problem is Problem.NO_BURNER


def test_a_drive_that_does_not_answer(bench):
    bench.script["drive-info"] = [[1, "ERROR: no"]]
    assert bench.run().end.problem is Problem.NO_ANSWER


def test_a_burner_unplugged_while_waiting(bench):
    bench.windows.discs = [False, None]
    assert bench.run().end.problem is Problem.NO_BURNER


def test_with_two_burners_the_person_chooses(bench):
    bench.script["scanbus"] = [[0, SCAN + SCAN.replace("E:\\", "F:\\").replace("ASUS", "LG")]]
    bench.answers[Stage.CHOOSING] = lambda progress: progress.drives[1]
    bench.run()
    assert bench.end.stage is Stage.READY
    assert all(c[c.index("--device") + 1] == "F:" for c in bench.calls if c[0] == "write")


NO_PROTECTION = DRIVE.replace("supported: yes", "supported: no")


def test_without_protection_it_asks_first(bench):
    bench.script["drive-info"] = [[0, NO_PROTECTION]]
    bench.run()
    assert bench.end.stage is Stage.ASKING  # the answer was no
    assert "write" not in bench.verbs


def test_without_protection_it_burns_if_told_to(bench):
    bench.script["drive-info"] = [[0, NO_PROTECTION]]
    bench.answers[Stage.ASKING] = lambda _: True
    assert bench.run().end.stage is Stage.READY


def test_a_burner_without_names_burns_without_them_and_says_so(bench):
    bench.script["drive-info"] = [
        [0, DRIVE.replace("CD-TEXT writing is supported.\n", "")],
    ]
    bench.run()
    assert bench.end.notes == (Note.NO_NAMES,)
    assert "CD_TEXT" not in (bench.folder / "disc.toc").read_text()


def test_a_rehearsal_comes_before_the_burn_when_asked(bench):
    bench.job.choices.rehearse = True
    bench.script["disk-info"].insert(0, [0, BLANK])
    bench.run()
    assert bench.end.stage is Stage.READY
    assert Stage.REHEARSING in bench.stages
    laser = [verb for verb in bench.verbs if verb in ("simulate", "unlock", "write")]
    assert laser == ["simulate", "unlock", "write", "unlock"]


def test_a_failed_rehearsal_keeps_the_disc(bench):
    bench.job.choices.rehearse = True
    bench.script["simulate"] = [[1, BROKEN]]
    bench.run()
    assert bench.end.problem is Problem.REHEARSAL
    assert "write" not in bench.verbs


@pytest.mark.parametrize("stage", [Stage.FINDING, Stage.WAITING, Stage.CHECKING, Stage.PREPARING])
def test_cancelling_before_the_laser_never_writes(bench, stage):
    bench.react = lambda progress: progress.stage is stage and bench.job.cancel()
    bench.run()
    assert "write" not in bench.verbs
    assert not bench.end.stage.over
    assert not bench.job.runner.work.exists()


def test_cancelling_during_the_burn_is_refused(bench):
    hold = bench.folder / "hold"
    said = []

    def react(progress):
        if progress.stage is Stage.BURNING and progress.sent and not said:
            said.append(bench.job.cancel())
            hold.unlink()

    bench.react = react
    hold.touch()
    bench.run()
    assert said == [False]
    assert bench.end.stage is Stage.READY


def test_songs_shorter_than_a_cd_allows_are_named(bench):
    bench.job.disc.tracks[1].seconds = 3
    bench.run()
    assert (bench.end.problem, bench.end.name) == (Problem.SHORT_SONG, "Song")
    assert bench.verbs == []


def test_a_song_that_vanished_is_named(bench, tmp_path):
    bench.job.disc.tracks[0].path = tmp_path / "gone.wav"
    bench.run()
    assert bench.end.problem is Problem.SONG
    assert "write" not in bench.verbs


def test_a_disc_that_fills_up_while_preparing_names_the_song(bench, monkeypatch):
    """There was room at the beginning, and then something else used it."""
    free = [1 << 40, 50 << 20]
    real = shutil.disk_usage

    def usage(folder):
        return real(folder)._replace(free=free.pop(0) if len(free) > 1 else free[0])

    bench.job.disc.tracks[0].title = "Ñandú"
    monkeypatch.setattr(shutil, "disk_usage", usage)
    bench.run()
    assert (bench.end.stage, bench.end.name) == (Stage.FAILED, "Ñandú")
    assert bench.end.problem is Problem.DISK_FULL
    assert "write" not in bench.verbs
    assert not bench.job.runner.work.exists()


@pytest.fixture
def ffmpeg_as(monkeypatch):
    """Change how ffmpeg is started."""
    start = subprocess.Popen

    def put(change):
        def other(command, **options):
            return start(change(command) if "ffmpeg" in command[0] else command, **options)

        monkeypatch.setattr(subprocess, "Popen", other)

    return put


def test_a_song_that_gets_stuck_is_named(bench, monkeypatch, ffmpeg_as):
    monkeypatch.setattr(programs, "PATIENCE", 0.5, raising=False)
    asleep = [sys._base_executable, "-I", "-S", "-c", "import time; time.sleep(12)"]
    ffmpeg_as(lambda _: asleep)
    began = time.monotonic()
    bench.run()
    assert (bench.end.problem, bench.end.name) == (Problem.SONG, "Song")
    assert time.monotonic() - began < 10


def test_a_song_that_is_slow_to_read_is_waited_for(bench, monkeypatch, ffmpeg_as):
    """Each song takes more than twice what a stuck program may."""
    monkeypatch.setattr(programs, "PATIENCE", 1.0, raising=False)
    ffmpeg_as(lambda command: [command[0], "-readrate", "2", *command[1:]])
    assert bench.run().end.stage is Stage.READY


def test_a_surprise_before_the_laser_is_a_failure_and_not_a_silence(bench):
    bench.windows.write_speeds = lambda _: 1 / 0
    assert bench.run().end.problem is Problem.PREPARE


def test_a_missing_program(bench, monkeypatch):
    bench.job.tools = None
    monkeypatch.setattr(Tools, "found", classmethod(lambda cls: None))
    assert bench.run().end.problem is Problem.MISSING


def test_the_engine_can_run_in_a_thread(bench):
    thread = threading.Thread(target=bench.run)
    thread.start()
    thread.join(30)
    assert bench.end.stage is Stage.READY


def test_the_record_keeps_the_names_that_were_asked_for(bench):
    bench.job.disc.tracks[0].title = "静かな風景"
    bench.run()
    record = bench.job.record.path
    assert readback.last_burn(bench.records) == record
    assert readback.asked_for(record) == cdtext.all_names(bench.job.disc)
    assert readback.asked_for(record)[1][0] == "Shizuka na fuukei"
