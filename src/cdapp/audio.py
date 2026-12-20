"""Turn the songs into one continuous CD master, without gaps that the files do not have.

Files that already hold CD audio are copied sample by sample. Everything else goes through one
conversion with dither. Loudness is never changed. Lossy files can decode to peaks above full
scale; only those peaks are held back, because cutting them off would be heard as clipping.
"""

import itertools
import re
import shutil
import wave
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from . import cdtext
from .disc import Disc, Track
from .programs import ProgramFailed, Runner, reading

FRAME = 588  # samples in one CD frame, and there are 75 frames in a second
TO_CD_RATE = "aresample=resampler=soxr:precision=28:osr=44100:osf=flt"
HOLD_PEAKS = "alimiter=limit=0.9997:attack=5:release=50:level=disabled:latency=enabled"
TO_16_BITS = "aresample=osf=s16:dither_method=triangular_hp"
SPARE = 100 << 20  # bytes of the disk that stay free, whatever a song turns out to be


class BadSong(Exception):
    def __init__(self, track: Track, reason: str):
        super().__init__(f"{track.path.name}: {reason}")
        self.track = track


class DiskFull(Exception):
    def __init__(self, track: Track):
        super().__init__(f"{track.path.name}: no space left on this PC to prepare it")
        self.track = track


@dataclass(frozen=True)
class Master:
    """What cdrdao needs. A data disc could be another Master with its own layout file."""

    layout: str  # name of the TOC file, inside the work folder
    starts: list[int]  # CD frames
    frames: int


def room_needed(disc: Disc) -> int:
    """Bytes of temporary files, at the worst moment."""
    master = disc.seconds * 44100 * 4
    converted = sum(
        track.seconds * (track.source.rate + 44100) * 8
        for track in disc.chosen
        if not track.source.exact
    )
    one_song = max(track.seconds * track.source.rate * 8 for track in disc.chosen)
    return int(master + converted + one_song)


def prepare(
    disc: Disc,
    ffmpeg: str,
    runner: Runner,
    on_song: Callable[[int], None],
    on_line: Callable[[str], None],
    names: bool = True,
) -> Master:
    work = runner.work
    lengths: list[Fraction] = []
    total = 0
    with wave.open(str(work / "master.wav"), "wb") as master:
        master.setparams((2, 2, 44100, 0, "NONE", ""))

        def add(part: Path) -> None:
            nonlocal total
            total += part.stat().st_size // 4
            with part.open("rb") as samples:
                while chunk := samples.read(1 << 20):
                    master.writeframesraw(chunk)
            part.unlink()

        for (exact, rate), found in itertools.groupby(
            enumerate(disc.chosen, 1), key=lambda each: (each[1].source.exact, each[1].source.rate)
        ):
            whole, group = work / "group.f32", list(found)
            for number, track in group:
                on_song(number)
                part = _decode(track, ffmpeg, runner, on_line)
                lengths.append(Fraction(part.stat().st_size // (4 if exact else 8), rate))
                if exact:
                    add(part)
                    continue
                # Songs that share a rate are converted together, so nothing breaks between them.
                with whole.open("ab") as output, part.open("rb") as samples:
                    shutil.copyfileobj(samples, output, 1 << 20)
                part.unlink()
            if not exact:
                add(_convert(whole, rate, group[-1][1], ffmpeg, runner, on_line))
        padding = -total % FRAME
        master.writeframesraw(bytes(padding * 4))
    starts = [int(at * 75) for at in itertools.accumulate(lengths[:-1], initial=Fraction())]
    text = layout_text(starts, cdtext.all_names(disc) if names else None)
    (work / "disc.toc").write_text(text, encoding="ascii")
    return Master("disc.toc", starts, (total + padding) // FRAME)


def _decode(track: Track, ffmpeg: str, runner: Runner, on_line) -> Path:
    source, part = track.source, runner.work / "song.raw"
    # The end of a recorded stream looks like a cut file, although nothing is missing.
    careful = source.lossless and not source.streamed
    strict = ["-xerror", "-err_detect", "explode"] if careful else []
    shape = {1: ["-af", "pan=stereo|c0=c0|c1=c0"], 2: []}.get(source.channels, ["-ac", "2"])
    form = "s16le" if source.exact else "f32le"
    command = [ffmpeg, "-v", "error", "-nostdin", "-y", *strict, *reading(track.path.resolve())]
    command += ["-map", "0:a:0", *shape, "-c:a", f"pcm_{form}", "-f", form, str(part)]

    def nameless(text: str) -> str:  # folders are nobody's business
        return text.replace(str(track.path.resolve()), track.path.name)

    second = (4 if source.exact else 8) * source.rate  # in bytes
    # A song says its length within a moment. One that goes on and on would fill the disk.
    most = (track.seconds * 1.05 + 5) * second

    def watch() -> None:
        size = part.stat().st_size if part.exists() else 0
        if size > most:
            raise BadSong(track, f"it holds more than the {track.seconds:.1f} seconds it says")
        _room(runner, track, size)  # which is copied next

    try:
        runner.run(
            command, on_line=lambda text: on_line(nameless(text)), must_move=True, watch=watch
        )
        watch()  # a quick one ends between two looks
    except ProgramFailed as error:
        raise BadSong(track, nameless(error.output).strip()[-300:]) from error
    seconds = part.stat().st_size / second
    # A lossy song may lose a moment at each end, but not its last notes.
    allowed = 0.05 if source.lossless else 0.25 + track.seconds * 0.01
    if seconds < track.seconds - allowed:
        raise BadSong(track, f"only {seconds:.1f} of {track.seconds:.1f} seconds can be read")
    return part


def _room(runner: Runner, track: Track, wanted: int = 0) -> None:
    if shutil.disk_usage(runner.work).free < SPARE + wanted:
        raise DiskFull(track)


def _convert(whole: Path, rate: int, last: Track, ffmpeg: str, runner: Runner, on_line) -> Path:
    """One resampling if the rate is not a CD's, then one reduction to 16 bits with dither.

    It does all the songs up to `last` together, so that is the one on the screen.
    """
    even, part = runner.work / "even.f32", runner.work / "group.s16"

    def apply(filters: list[str], source: Path, source_rate: int, form: str, target: Path) -> str:
        command = [ffmpeg, "-hide_banner", "-nostats", "-nostdin", "-y"]
        command += ["-f", "f32le", "-ar", str(source_rate), "-ac", "2", *reading(source, "f32le")]
        command += ["-af", ",".join(filters), "-c:a", f"pcm_{form}", "-f", form, str(target)]
        return runner.run(command, must_move=True, watch=lambda: _room(runner, last))

    resample = [] if rate == 44100 else [TO_CD_RATE]
    measure = "astats=measure_perchannel=none:measure_overall=Peak_level"
    report = apply([*resample, measure], whole, rate, "f32le", even)
    whole.unlink()
    peak = float(re.search(r"Peak level dB: (\S+)", report)[1])
    if peak > 0:
        on_line(f"peaks {peak:.1f} dB above full scale are held back; loudness is not changed")
    apply([*([HOLD_PEAKS] if peak > 0 else []), TO_16_BITS], even, 44100, "s16le", part)
    even.unlink()
    return part


# The layout file that cdrdao reads, with the names on the disc.


def _quoted(value: str) -> str:
    # A backslash before digits would be read as a number, so it is written as one.
    return "".join(
        chr(byte) if byte < 0x80 and byte not in (0x22, 0x5C) else f"\\{byte:03o}"
        for byte in value.encode("latin-1")
    )


def msf(frames: int) -> str:
    return f"{frames // 4500:02}:{frames // 75 % 60:02}:{frames % 75:02}"


def layout_text(starts: list[int], names: list[tuple[str, str]] | None) -> str:
    def block(entry: tuple[str, str]) -> list[str]:
        title, performer = map(_quoted, entry)
        return ["LANGUAGE 0 {", f'TITLE "{title}"', f'PERFORMER "{performer}"', "}"]

    lines = ["CD_DA"]
    if names:
        lines += ["CD_TEXT {", "LANGUAGE_MAP { 0 : EN }", *block(names[0]), "}"]
    for index, start in enumerate(starts):
        lines.append("TRACK AUDIO")
        if names:
            lines += ["CD_TEXT {", *block(names[index + 1]), "}"]
        length = f" {msf(starts[index + 1] - start)}" if index + 1 < len(starts) else ""
        lines.append(f'FILE "master.wav" {msf(start)}{length}')
    return "\n".join(lines) + "\n"
