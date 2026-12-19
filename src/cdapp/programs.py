"""Find and run the programs that do the work: ffprobe, ffmpeg and cdrdao.

Their output goes to a file, never to a pipe. If this program stopped in the middle of a burn,
cdrdao would not notice and would finish the disc.
"""

import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find(name: str) -> str | None:
    if getattr(sys, "frozen", False):  # installed: only the programs that came with it
        own = (Path(sys.executable).parent / "tools").glob(f"*/{name}.exe")
        return next(map(str, own), None)
    places = [os.environ.get("CDAPP_TOOLS"), Path(__file__).parents[2] / ".tools"]
    for place in filter(None, places):
        for folder in (Path(place), Path(place, name)):
            if (folder / f"{name}.exe").is_file():
                return str(folder / f"{name}.exe")
    return shutil.which(name)


class Cancelled(Exception):
    pass


class ProgramFailed(Exception):
    def __init__(self, output: str):
        super().__init__(output[-2000:])
        self.output = output


class Runner:
    def __init__(self, work: Path, cancelled: threading.Event | None = None):
        self.work = work
        self.cancelled = cancelled or threading.Event()
        self._count = 0

    def run(
        self,
        command: list[str],
        *,
        timeout: float | None = None,
        on_line: Callable[[str], None] | None = None,
        must_finish: bool = False,
        record: Path | None = None,
    ) -> str:
        """Run to the end and return what it printed. `must_finish` ignores a cancellation.

        With `record`, the program prints at the end of that file. Nobody else may write in it
        until the program is done.
        """
        if self.cancelled.is_set() and not must_finish:
            raise Cancelled
        self._count += 1
        log = record or self.work / f"{self._count:03}.log"
        try:
            output = log.open("ab")
        except OSError:  # another program holds the record
            log = self.work / f"{self._count:03}.log"
            output = log.open("ab")
        with output:
            start = output.tell()
            process = subprocess.Popen(
                command,
                cwd=self.work,
                stdout=output,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=HIDDEN,
            )
        lines, limit = _Lines(log, start, on_line), time.monotonic() + (timeout or float("inf"))
        try:
            while process.poll() is None:
                lines.read()
                if self.cancelled.is_set() and not must_finish:
                    raise Cancelled
                if time.monotonic() > limit:
                    raise ProgramFailed(_text(log, start) + "\n(no answer in time)")
                time.sleep(0.05)
        finally:
            # Whatever went wrong here, a disc that is being written is never abandoned.
            if not must_finish or timeout:
                process.kill()
            process.wait()
        lines.read(last=True)
        if process.returncode:
            raise ProgramFailed(_text(log, start))
        return _text(log, start)


def _text(log: Path, start: int) -> str:
    with log.open("rb") as file:
        file.seek(start)
        return file.read().decode("utf-8", errors="replace")


class _Lines:
    """New lines of a growing file. cdrdao rewrites its progress line with a carriage return."""

    def __init__(self, log: Path, start: int, on_line: Callable[[str], None] | None):
        self.log, self.on_line, self.at, self.rest = log, on_line, start, b""

    def read(self, last: bool = False) -> None:
        if not self.on_line:
            return
        with self.log.open("rb") as file:
            file.seek(self.at)
            new = file.read()
        self.at += len(new)
        *lines, self.rest = (self.rest + new).replace(b"\r", b"\n").split(b"\n")
        if last:
            lines.append(self.rest)
        for line in lines:
            if line.strip():
                self.on_line(line.decode("utf-8", errors="replace").strip())
