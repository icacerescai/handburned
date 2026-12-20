"""Find and run the programs that do the work: ffprobe, ffmpeg and cdrdao.

Their output goes to a file, never to a pipe. If this program stopped in the middle of a burn,
cdrdao would not notice and would finish the disc.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import IO

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOOK = 0.05  # seconds between looks at a program
PATIENCE = 60.0  # seconds without reading or writing anything; a slow disc still moves
LONGEST = 16 << 20  # bytes of an answer; some songs carry a picture written as text

# What a song can be, whatever its file is called. Each of these holds its own sound. A playlist,
# which sends the reader to other files, is none of them.
SONGS = (
    "aac,ac3,aiff,amr,ape,asf,au,avi,caf,dsf,dts,dtshd,eac3,flac,flv,iff,loas,matroska,mlp,mov,mp3,"
    "mpc,mpc8,mpeg,mpegts,ogg,oma,rm,shn,tak,truehd,tta,voc,w64,wav,wv,xwma"
)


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


def reading(file: Path | str, formats: str = SONGS) -> list[str]:
    """How ffmpeg and ffprobe are given every file: only from this PC, and only as a song."""
    return ["-protocol_whitelist", "file", "-format_whitelist", formats, "-i", str(file)]


class Cancelled(Exception):
    pass


class ProgramFailed(Exception):
    def __init__(self, output: str):
        super().__init__(output[-2000:])
        self.output = output


class _Stillness:
    """How long a program has not read or written a single byte.

    It counts looks and not hours, so a PC that slept does not take its programs for stuck ones.
    """

    def __init__(self, process: subprocess.Popen):
        self.process, self.moved, self.looks = process, (0, 0), 0

    def check(self) -> None:
        counts = (ctypes.c_uint64 * 6)()  # IO_COUNTERS begins with how many reads and writes
        handle = ctypes.c_void_p(int(self.process._handle))  # type: ignore[attr-defined]
        ctypes.windll.kernel32.GetProcessIoCounters(handle, counts)
        moved = (counts[0], counts[1])
        self.looks = self.looks + 1 if moved == self.moved else 0
        self.moved = moved
        if self.looks * LOOK > PATIENCE:
            raise ProgramFailed(f"(stopped: it did nothing for {PATIENCE:.0f} seconds)")


def ask(command: list[str]) -> tuple[bytes, bytes]:
    """What a program that only reads says, and what it warns of.

    It fails if the program gets stuck or says more than anybody needs.
    """
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        creationflags=HIDDEN,
    )
    said, warned = bytearray(), bytearray()

    def keep(pipe: IO[bytes], kept: bytearray) -> None:
        while len(kept) <= LONGEST and (more := os.read(pipe.fileno(), 1 << 16)):
            kept += more

    def short_enough() -> None:
        if max(len(said), len(warned)) > LONGEST:
            raise ProgramFailed("(stopped: its answer has no end)")

    pairs = ((process.stdout, said), (process.stderr, warned))
    listeners = [threading.Thread(target=keep, args=pair, daemon=True) for pair in pairs]
    for listener in listeners:
        listener.start()
    stillness = _Stillness(process)
    try:
        while process.poll() is None:
            short_enough()
            stillness.check()
            with suppress(subprocess.TimeoutExpired):
                process.wait(LOOK)
    finally:
        process.kill()
        process.wait()
    for listener in listeners:
        listener.join()
    short_enough()
    return bytes(said), bytes(warned)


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
        must_move: bool = False,
        watch: Callable[[], None] | None = None,
        record: Path | None = None,
    ) -> str:
        """Run to the end and return what it printed. `must_finish` ignores a cancellation.

        `must_move` stops a program that neither reads nor writes for too long. `watch` is called
        all the time while it runs, and what it raises stops the program too.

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
        stillness = _Stillness(process)
        try:
            while process.poll() is None:
                lines.read()
                if self.cancelled.is_set() and not must_finish:
                    raise Cancelled
                if time.monotonic() > limit:
                    raise ProgramFailed(_text(log, start) + "\n(no answer in time)")
                if must_move:
                    stillness.check()
                if watch:
                    watch()
                time.sleep(LOOK)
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
