"""What happened in each burn, kept in a file so that nobody has to copy it.

cdrdao writes into the same file by itself. If this program stops in the middle of a burn, the rest
of what cdrdao says is still kept.

The record can be shown to somebody who helps, so the names of the music are not in it. The ones
asked for the CD are beside it, in a file of their own, to compare them with the finished disc.
"""

import json
import os
from datetime import datetime
from pathlib import Path

from .brand import NAME

KEPT = 10
NAMES = ".names.json"


def usual_folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home(), NAME, "records")


class Record:
    """Nothing here may spoil a burn. If the file cannot be written, the burn goes on without it."""

    def __init__(self, folder: Path):
        self.path: Path | None = None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            while not self.path:
                now = datetime.now()
                path = folder / f"{now:%Y-%m-%d %H.%M.%S}.{now.microsecond // 1000:03}.txt"
                try:
                    path.touch(exist_ok=False)
                    self.path = path
                except FileExistsError:
                    continue  # two in the same millisecond
        except OSError:
            return
        self.line(f"{NAME}, {now:%Y-%m-%d}")
        for old in sorted(folder.glob("????-??-?? ??.??.??.???.txt"))[:-KEPT]:
            try:
                old.with_suffix(NAMES).unlink(missing_ok=True)
                old.unlink()
            except OSError:
                pass  # it is open somewhere

    def keep_names(self, names: list[tuple[str, str]]) -> None:
        if not self.path:
            return
        try:
            self.path.with_suffix(NAMES).write_text(json.dumps(names), encoding="ascii")
        except OSError:
            pass

    def line(self, text: str) -> None:
        """Closing the file each time leaves every line safe with Windows."""
        if not self.path:
            return
        try:
            with self.path.open("a+b") as file:
                if file.tell():
                    file.seek(-1, os.SEEK_END)
                    if file.read(1) != b"\n":
                        file.write(b"\n")
                file.write(f"{datetime.now():%H:%M:%S}  {text}\n".encode())
        except OSError:
            pass
