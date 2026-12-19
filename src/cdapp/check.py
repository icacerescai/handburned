"""Try this copy of the program on this PC, with everything it does before the laser.

It never asks a burner to write. The burner, if there is one, is only read.
"""

import json
import shutil
import traceback
from dataclasses import asdict
from pathlib import Path

from .burning import Problem, Progress
from .cdrdao import Drive
from .engine import Choices, Failed, Job, Listener, Tools
from .folder import FolderError, read_folder


class BeforeTheLaser(Job):
    """The same job as a burn. It leaves what would be burned in `kept` and ends there."""

    def __init__(self, kept: Path, report: dict, burner: bool, *arguments):
        self.kept, self.report, self.burner = kept, report, burner
        super().__init__(*arguments)

    def _run(self) -> None:
        self.tools = Tools.found()
        if not self.tools:
            raise Failed(Problem.MISSING)
        self.report["tools"] = asdict(self.tools)
        try:
            if not self.burner:
                raise Failed(Problem.NO_BURNER)
            self.drive = self._find_drive()
            self.report["drive"] = asdict(self.drive)
            if self._windows_sees_a_disc() and (disc_in := self._look()):
                self.report["disc"] = asdict(disc_in)
        except Failed as failure:  # the music can be prepared without a burner too
            self.report["drive_problem"] = failure.problem.value
            if "drive" not in self.report:
                self.drive = Drive("", "", names=True)
        master = self._prepare()
        self.report["master"] = asdict(master)
        for name in (master.layout, "master.wav"):
            shutil.copyfile(self.runner.work / name, self.kept / name)


def check(music: Path, result: Path, burner: bool = True) -> int:
    """Write `report.json` in `result`, with the recording that would be burned. 0 if it is good.

    Without `burner` no drive is asked for anything, not even which one it is.
    """
    result.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    report: dict = {"lines": lines}

    def progress(told: Progress) -> None:
        if told.problem:
            report["problem"] = told.problem.value

    first = Listener(
        progress, lines.append, lambda *_: None, lambda question: next(iter(question.drives), None)
    )
    try:
        disc = read_folder(music)
        report["songs"] = [[track.title, track.source.codec] for track in disc.chosen]
        BeforeTheLaser(result, report, burner, disc, first, Choices()).run()
    except FolderError as error:
        report["problem"] = f"{error.trouble.value} {error.name}".strip()
    except Exception:
        report["problem"] = traceback.format_exc()
    good = "master" in report and "problem" not in report
    text = json.dumps(report, indent=2, ensure_ascii=False)
    (result / "report.json").write_text(text, encoding="utf-8")
    return 0 if good else 1
