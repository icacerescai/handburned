"""Understand what cdrdao prints. Written from its source (1.2.6) and from real output."""

import re
from dataclasses import dataclass

ONE_SPEED = 176.4  # kB/s
NOT_READY = "Unit not ready, still trying..."


@dataclass(frozen=True)
class Drive:
    device: str  # such as "E:"
    name: str
    speed: int = 0  # fastest writing speed, 0 if it cannot write
    protected: bool = False  # goes on after an interruption instead of ruining the disc
    names: bool = False  # can write CD-Text


@dataclass(frozen=True)
class Blank:
    """The disc in the drive, as far as it can be known without writing."""

    blank: bool
    rewritable: bool
    maker: str  # empty when it is not a recognisable CD-R
    frames: int  # room, 0 when it is not told


def devices(scan: str) -> list[Drive]:
    found = re.findall(r"^\s*([A-Za-z]:)\\?\s*:\s*(.+?)\s*$", scan, re.M)
    return [
        Drive(device, " ".join(part.strip() for part in about.split(",")[:2]))
        for device, about in found
    ]


def drive(known: Drive, info: str) -> Drive:
    speed = re.search(r"Maximum writing speed:\s*(\d+) kB/s", info)
    return Drive(
        known.device,
        known.name,
        round(int(speed[1]) / ONE_SPEED) if speed else 0,
        bool(re.search(r"(BurnProof|JustLink) supported:\s*yes", info)),
        "CD-TEXT writing is supported" in info,
    )


def blank(info: str) -> Blank | None:
    """None when cdrdao could not tell what is in the drive."""
    empty = re.search(r"CD-R empty\s*:\s*(yes|no)\b", info)
    if not empty:
        return None
    rewritable = re.search(r"CD-RW\s*:\s*yes\b", info)
    room = re.search(r"Total Capacity\s*:\s*[\d:]+\s*\((\d+) blocks", info)
    maker = re.search(r"CD-R medium\s*:\s*([^\r\n]+)", info)
    name = maker[1].strip() if maker else ""
    return Blank(
        empty[1] == "yes",
        bool(rewritable),
        "" if name.lower() in ("n/a", "unknown") else name,
        int(room[1]) if room else 0,
    )


def sent(line: str) -> float | None:
    """Fraction of the music sent to the drive. The disc's own rings print no buffer."""
    match = re.search(r"Wrote (\d+) of (\d+) MB \(Buffer", line)
    return min(1.0, int(match[1]) / int(match[2])) if match and int(match[2]) else None


def touched(output: str) -> bool:
    """Whether anything may have been written on the disc."""
    marks = ("Writing lead-in", "Writing CD-TEXT lead-in", "Writing track", "Wrote ")
    return any(mark in output for mark in marks)


def wants_raw_driver(output: str) -> bool:
    """The drive refused the usual way of writing, before its laser did anything."""
    return "Cannot setup write parameters" in output and not touched(output)


def choose_speed(offered: list[int]) -> int | None:
    """About half of the fastest, but at least 16x when there is one.

    The fastest speed leaves the least margin, and today's discs are not made for the slowest.
    """
    if not offered:
        return None
    limit = max(16, max(offered) // 2)
    return max((speed for speed in offered if speed <= limit), default=min(offered))
