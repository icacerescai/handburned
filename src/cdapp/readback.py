"""Read the names of a finished disc and compare them with the ones that were asked for.

cdrdao prints every CD-Text pack as the drive gives it (`cdtext -v 4`). The names are put together
here from those bytes, as the standard says, and not by the program that wrote them.
"""

import binascii
import json
import re
from pathlib import Path

from .record import NAMES

PACK = re.compile(r"((?:[0-9a-f]{2} ){3}[0-9a-f]{2}): ((?:[0-9a-f]{2} ){12}) CRC: (\S\S \S\S)")
TITLE, ARTIST, SUMMARY = 0x80, 0x81, 0x8F
JAPANESE = 0x80

Names = list[tuple[str, str]]  # title and artist: the disc, then each song


def packs(said: str) -> list[bytes]:
    """The 18 bytes of each pack that cdrdao printed."""
    return [bytes.fromhex("".join(found.groups())) for found in PACK.finditer(said)]


def whole(pack: bytes) -> bool:
    """Whether the check number of this pack is right."""
    return binascii.crc_hqx(pack[:16], 0) ^ 0xFFFF == int.from_bytes(pack[16:], "big")


def names(found: list[bytes]) -> Names:
    """The names in the first language of the disc. Empty if the packs do not say enough."""
    first = [pack for pack in found if not pack[3] & 0x70]
    summary = b"".join(pack[4:16] for pack in first if pack[0] == SUMMARY)
    if len(summary) < 3:
        return []
    encoding = "cp932" if summary[0] == JAPANESE else "latin-1"
    columns = []
    for kind in (TITLE, ARTIST):
        text = b"".join(pack[4:16] for pack in first if pack[0] == kind)
        each = [part.decode(encoding, "replace") for part in text.split(b"\0")]
        count = summary[2] - summary[1] + 2  # one more, for the disc itself
        columns.append((each + [""] * count)[:count])
    return list(zip(*columns, strict=True))


def asked_for(record: Path) -> Names:
    """What a burn was asked to write. Empty if nobody kept it."""
    try:
        kept = json.loads(record.with_suffix(NAMES).read_text(encoding="ascii"))
    except (OSError, ValueError):
        return []
    return [(title, artist) for title, artist in kept]


def last_burn(records: Path) -> Path | None:
    """The newest record of a burn that wrote names and finished."""
    for record in sorted(records.glob("*.txt"), reverse=True):
        if asked_for(record) and "Writing finished successfully" in record.read_text(
            encoding="utf-8", errors="replace"
        ):
            return record
    return None


def compare(wanted: Names, said: str) -> tuple[bool, list[str]]:
    """Whether the disc says what was asked for, and the lines that explain it."""
    found = packs(said)
    if not found:
        return False, [
            "The burner gave no names back.",
            "Either the disc has none, or this burner cannot read them. This does not say which.",
            "A player that shows names, such as the one in a car, can tell.",
        ]
    lines, wrong = [], 0
    read = names(found)
    for place in range(max(len(wanted), len(read))):
        label = f"{place:2}" if place else "CD"
        want = wanted[place] if place < len(wanted) else ("", "")
        have = read[place] if place < len(read) else ("", "")
        if want == have:
            lines.append(f"{label}  same       {' / '.join(have)}")
        else:
            wrong += 1
            lines.append(f"{label}  DIFFERENT  asked for: {' / '.join(want)}")
            lines.append(f"               on the disc: {' / '.join(have)}")
    damaged = sum(not whole(pack) for pack in found)
    lines.append("")
    if damaged:
        lines.append(f"{damaged} of {len(found)} pieces did not pass their check number.")
    if wrong:
        lines.append(f"The burner reads names back, but {wrong} of {len(wanted)} are different.")
    else:
        lines.append("The burner can read the names back, and all are the ones asked for.")
    return not wrong and not damaged, lines
