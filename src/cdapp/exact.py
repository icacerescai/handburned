"""Read the music of a finished disc and compare it with the songs, sample by sample.

It only reads. Here one sample is a pair, left and right, so there are 44,100 in a second.
"""

import mmap
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from . import hardware
from .audio import FRAME, Master
from .disc import Disc

SAMPLE = 4  # bytes
SECTOR = FRAME * SAMPLE
WAV_HEADER = 44
AT_ONCE = 26  # sectors; Windows reads at most 64 KB in one go
TRIES = 5
TOO_MANY = 750  # unreadable sectors, ten seconds of music
REACH = 8 * FRAME  # samples; no pair of drives moves the music further
PLACES = 40  # where the offset is measured
WINDOW = 44  # samples in one millisecond


class TooDamaged(Exception):
    pass


@dataclass
class Reading:
    again: Counter = field(default_factory=Counter)  # sectors that did not come at the first try
    lost: set[int] = field(default_factory=set)


@dataclass
class Song:
    number: int
    exact: bool
    compared: int
    different: int
    again: int  # sectors
    missing: int  # samples that the drive could not give


def read(device: str, end: int, target: Path, on_share: Callable[[float], None]) -> Reading:
    """All the sound of the disc into a file. Sectors that cannot be read are left as zeros."""
    reading = Reading()
    with target.open("wb") as out:
        for start in range(0, end, AT_ONCE):
            count = min(AT_ONCE, end - start)
            data = _sound(device, start, count)
            if data is None:
                data = b"".join(_one(device, at, reading) for at in range(start, start + count))
            out.write(data)
            on_share((start + count) / end)
    return reading


def _one(device: str, sector: int, reading: Reading) -> bytes:
    for _ in range(TRIES):
        reading.again[sector] += 1
        data = _sound(device, sector, 1)
        if data is not None:
            return data
    reading.lost.add(sector)
    if len(reading.lost) >= TOO_MANY:
        raise TooDamaged
    return bytes(SECTOR)


def _sound(device: str, sector: int, count: int) -> bytes | None:
    try:
        data = hardware.read_sound(device, sector, count)
    except OSError as error:
        if getattr(error, "winerror", None) in hardware.NO_DISC:
            raise hardware.DriveGone(device) from error
        return None
    return data if len(data) == count * SECTOR else None


@contextmanager
def opened(path: Path, skip: int = 0):
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        whole = memoryview(data)
        view = whole[skip:]
        try:
            yield view
        finally:
            view.release()
            whole.release()


def find_offset(master: memoryview, disc: memoryview) -> int | None:
    """How many samples later the music is on the disc, or None if it is other music."""
    samples, votes = len(master) // SAMPLE, Counter()
    for place in range(PLACES):
        at = samples * (2 * place + 1) // (2 * PLACES)
        piece = bytes(master[at * SAMPLE : (at + FRAME) * SAMPLE])
        if len(piece) < SECTOR or piece == piece[:SAMPLE] * FRAME:
            continue  # silence is the same everywhere
        first = max(0, at - REACH)
        around = bytes(disc[first * SAMPLE : (at + FRAME + REACH) * SAMPLE])
        found = around.find(piece)
        while found >= 0:
            if found % SAMPLE == 0:
                votes[first + found // SAMPLE - at] += 1
            found = around.find(piece, found + 1)
    return max(votes, key=lambda offset: (votes[offset], -abs(offset))) if votes else None


def compare(
    songs: Disc, master: Master, sent: memoryview, disc: memoryview, offset: int, reading: Reading
) -> list[Song]:
    ends = [*master.starts[1:], master.frames]
    return [
        _song(number, track.source.exact, start * FRAME, end * FRAME, sent, disc, offset, reading)
        for number, (track, start, end) in enumerate(
            zip(songs.chosen, master.starts, ends, strict=True), 1
        )
    ]


def _song(number, exact, start, end, sent, disc, offset, reading) -> Song:
    first, last = max(0, start + offset), min(len(disc) // SAMPLE, end + offset)
    compared = different = 0
    sectors = range(first // FRAME, -(-last // FRAME))
    for sector in sectors:
        if sector in reading.lost:
            continue
        a, b = max(first, sector * FRAME), min(last, (sector + 1) * FRAME)
        there = disc[a * SAMPLE : b * SAMPLE]
        here = sent[(a - offset) * SAMPLE : (b - offset) * SAMPLE]
        compared += b - a
        if here != there:
            pairs = zip(here.cast("I"), there.cast("I"), strict=True)
            different += sum(one != other for one, other in pairs)
    again = sum(sector in reading.again for sector in sectors)
    return Song(number, exact, compared, different, again, end - start - compared)


def window(
    songs: Disc, master: Master, sent: memoryview, disc: memoryview, offset: int
) -> dict[str, object]:
    """One millisecond around the loudest sample near the middle of the longest song.

    A song that was copied is preferred, because there the samples are the ones in the file.
    """
    ends = [*master.starts[1:], master.frames]
    exact = [track.source.exact for track in songs.chosen]
    index = max(range(len(ends)), key=lambda i: (exact[i], ends[i] - master.starts[i]))
    start, end = master.starts[index] * FRAME, ends[index] * FRAME
    middle = (start + end) // 2
    near = sent[(middle - 22050) * SAMPLE : (middle + 22050) * SAMPLE].cast("h")
    loudest = max(range(len(near)), key=lambda i: abs(near[i])) // 2
    at = middle - 22050 + loudest - WINDOW // 2

    def sides(data: memoryview, first: int) -> dict[str, list[int]]:
        values = data[first * SAMPLE : (first + WINDOW) * SAMPLE].cast("h").tolist()
        return {"left": values[::2], "right": values[1::2]}

    return {
        "song": index + 1,
        "second": round((at - start) / 44100, 4),
        "compared_with": "file" if exact[index] else "prepared master",
        "before": sides(sent, at),
        "disc": sides(disc, at + offset),
    }
