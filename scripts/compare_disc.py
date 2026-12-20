"""Prove that the music on a finished CD is the music in the folder, sample by sample.

It only reads. It never writes, erases or opens the tray, and the folder is not touched. The songs
are prepared again as for a burn, the disc is read, and both are compared. The temporary copies are
deleted at the end.

    uv run --locked python scripts/compare_disc.py "C:/Music/Some album"

If songs were left out or moved before the burn, say which ones, in the order of the disc, with the
numbers they have in the folder: --songs 1,2,5,4
"""

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from cdapp import audio, exact, hardware, plugged
from cdapp.disc import Disc
from cdapp.folder import FolderError, read_folder
from cdapp.programs import ProgramFailed, Runner, find


class Stopped(Exception):
    """There is nothing to compare, and this says why."""


def main(arguments: list[str]) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    asked = argparse.ArgumentParser(description="Compare a finished CD with its folder.")
    asked.add_argument("folder", type=Path)
    asked.add_argument("--songs", help="the songs of the disc in order, such as 1,2,5,4")
    asked.add_argument("--drive", help="the drive with the disc, such as E:")
    asked.add_argument("--json", type=Path, help="write the results and one millisecond of sound")
    chosen = asked.parse_args(arguments)
    try:
        with hardware.awake(), tempfile.TemporaryDirectory(prefix="cd-") as work:
            result = compare(chosen, Path(work))
    except Stopped as reason:
        print(reason)
        return 2
    if chosen.json:
        chosen.json.write_text(json.dumps(result, indent=1) + "\n", encoding="ascii")
        print(f"\nThe results are in {chosen.json.name}, without names.")
    return 0 if result["equal"] else 1


def compare(chosen: argparse.Namespace, work: Path) -> dict:
    ffmpeg = find("ffmpeg")
    if not ffmpeg:
        raise Stopped("ffmpeg is missing.")
    if plugged.cdrdao_at_work():
        raise Stopped("A disc is being burned now. Try again when it is done.")
    songs = the_songs(chosen.folder, chosen.songs)
    device, starts, end = the_disc(chosen.drive)
    if shutil.disk_usage(work).free < audio.room_needed(songs) + end * exact.SECTOR + (200 << 20):
        raise Stopped("There is not enough free space for the temporary copies.")

    print("Preparing the songs as for a burn.", flush=True)
    quiet = lambda told: None  # noqa: E731
    try:
        master = audio.prepare(songs, ffmpeg, Runner(work), quiet, quiet, names=False)
    except (audio.BadSong, audio.DiskFull, ProgramFailed) as error:
        raise Stopped(f"The songs cannot be prepared. {error}") from error
    if (starts, end) != (master.starts, master.frames):
        raise Stopped(
            f"The disc has {len(starts)} songs and lasts {audio.msf(end)}. "
            f"The folder gives {len(master.starts)} songs and {audio.msf(master.frames)}.\n"
            "The songs do not begin at the same places, so this is not the same disc. If songs "
            "were left out or moved, use --songs."
        )

    print(f"Reading the disc in drive {device[0]}. Nothing is written.", flush=True)
    copy, told = work / "disc.raw", 0

    def share(done: float) -> None:
        nonlocal told
        if int(done * 10) > told:
            told = int(done * 10)
            print(f"  {told * 10}%", flush=True)

    try:
        reading = exact.read(device, end, copy, share)
    except exact.TooDamaged:
        raise Stopped("Too much of this disc cannot be read.") from None
    except hardware.DriveGone:
        raise Stopped("The disc or the drive is gone.") from None

    with exact.opened(work / "master.wav", exact.WAV_HEADER) as sent, exact.opened(copy) as disc:
        offset = exact.find_offset(sent, disc)
        if offset is None:
            raise Stopped("The songs begin at the same places, but the music is not the same.")
        found = exact.compare(songs, master, sent, disc, offset, reading)
        sound = exact.window(songs, master, sent, disc, offset)
    return report(songs, found, offset, sound, len(reading.lost))


def the_songs(folder: Path, order: str | None) -> Disc:
    try:
        songs = read_folder(folder)
    except FolderError as error:
        raise Stopped(f"The folder cannot be used: {error.trouble.value} {error.name}") from error
    except OSError as error:
        raise Stopped(f"The folder cannot be used: {error.strerror}.") from error
    if order:
        try:
            numbers = [int(number) for number in order.split(",")]
            if min(numbers) < 1 or len(set(numbers)) != len(numbers):
                raise ValueError
            songs.tracks = [songs.tracks[number - 1] for number in numbers]
        except (ValueError, IndexError):
            raise Stopped(f"--songs needs numbers from 1 to {len(songs.tracks)}.") from None
    return songs


def the_disc(device: str | None) -> tuple[str, list[int], int]:
    found = []
    for letter in [device.rstrip(":\\/").upper() + ":"] if device else plugged.letters():
        try:
            found.append((letter, *hardware.read_toc(letter)))
        except (OSError, ValueError, hardware.DriveGone):
            continue  # empty, or not a music CD
    if not found:
        raise Stopped("There is no finished music CD in the drive.")
    if len(found) > 1:
        raise Stopped(f"There is more than one disc. Use --drive {found[0][0]} or another.")
    return found[0]


def report(songs: Disc, found: list[exact.Song], offset: int, sound: dict, lost: int) -> dict:
    print("\nSong     Compared  Different  Read again  Offset  Compared with")
    for song in found:
        source = "the file" if song.exact else "the prepared master"
        print(
            f"{song.number:4} {song.compared:12,} {song.different:10,} {song.again:11,} "
            f"{offset:7} {source}"
        )
    compared = sum(song.compared for song in found)
    different = sum(song.different for song in found)
    missing = sum(song.missing for song in found)
    equal = not different and not lost
    print(f" all {compared:12,} {different:10,} {sum(song.again for song in found):11,}\n")
    lines = []
    if equal:
        lines.append("All the samples compared are equal.")
    if different:
        lines.append(f"Samples that are different: {different:,}.")
    if lost:
        lines.append(f"Sectors that could not be read: {lost:,}. This proves nothing about them.")
    elif missing:
        lines.append(f"Samples at one end that the drive cannot reach, not compared: {missing:,}.")
    covers = covered(songs)
    print("\n".join([*lines, "", *covers]))
    return {
        "equal": equal,
        "sample": "one pair, left and right, of 16 bits each, 44100 in a second",
        "covers": " ".join(covers),
        "offset": offset,
        "not_compared": missing,
        "unreadable_sectors": lost,
        "songs": [
            {
                "song": song.number,
                "compared_with": "file" if song.exact else "prepared master",
                "samples_compared": song.compared,
                "samples_different": song.different,
                "sectors_read_again": song.again,
            }
            for song in found
        ],
        "window": sound,
    }


def covered(songs: Disc) -> list[str]:
    """What the comparison says about these songs, and no more than that."""
    copied = [str(number) for number, t in enumerate(songs.chosen, 1) if t.source.exact]
    decoded = [str(number) for number, t in enumerate(songs.chosen, 1) if not t.source.lossless]
    converted = [
        str(number)
        for number, t in enumerate(songs.chosen, 1)
        if t.source.lossless and not t.source.exact
    ]
    lines = ["What this covers. A sample is one pair, left and right."]
    if copied:
        lines.append(
            f"Copied: {', '.join(copied)}. The file is lossless, 16 bit and 44.1 kHz, so the disc "
            "is compared with the samples in the file."
        )
    if converted:
        lines.append(
            f"Converted: {', '.join(converted)}. The file has another resolution and was converted "
            "before the burn, so the disc is compared with the prepared master and not the file."
        )
    if decoded:
        lines.append(
            f"Decoded: {', '.join(decoded)}. The file is lossy, such as an MP3, and was decoded "
            "before the burn, so the disc is compared with the prepared master and not the file."
        )
    lines.append(
        "The offset is how many samples later the music is on the disc. It adds what the burner "
        "moved when writing and what this drive moves when reading."
    )
    return lines


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
