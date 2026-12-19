"""The names that go on the CD itself, for players that show them (CD-Text).

A CD holds Latin letters (ISO-8859-1). The standard also has Japanese, but cdrdao 1.2.6 does not
mark its packs as double-byte, so a player would get a damaged block; docs/names.md has the proof.
A name that cannot be written whole is never written in part, and never as question marks. The
person can give another. Until then the CD says how it sounds, if that can be told, or a plain name.
"""

import unicodedata
from bisect import bisect_right
from dataclasses import dataclass
from enum import Enum

from . import latin
from .disc import Disc, Track

MARKS = str.maketrans(
    {
        **dict.fromkeys("‘’‛′ʼ", "'"),
        **dict.fromkeys("“”„‟″「」『』", '"'),
        **dict.fromkeys("‐‑‒–—―−", "-"),
        **{"‚": ",", "…": "...", "‹": "<", "›": ">", "⁄": "/", "•": "·", "・": "·"},
        **{"〜": "~", "、": ",", "。": ".", "♯": "#", "♭": "b", "€": "EUR"},
        # Files cannot have the usual ones in their names, so people write these.
        **{"∕": "/", "⧸": "/", "⧹": "\\", "∖": "\\", "꞉": ":", "∶": ":", "∗": "*", "∣": "|"},
    }
)  # nobody reads another name in these
PLAIN = MARKS | str.maketrans(
    {
        **{"Œ": "OE", "œ": "oe", "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "ı": "i", "ẞ": "SS"},
        **{"Ħ": "H", "ħ": "h", "Ŧ": "T", "ŧ": "t", "Ŋ": "N", "ŋ": "n", "Ə": "E", "ə": "e"},
    }
)
PACKS = 255  # of 12 bytes; there are 256 places, and the last one is left alone
LONGEST = 159  # characters of one name, and then a zero
NO_ARTIST, MANY_ARTISTS, NO_TITLE = "Unknown artist", "Various artists", "Music CD"


def _plain(text: str) -> tuple[str, str]:
    """The same name in Latin letters, and what has no place in them."""
    kept, lost = [], []
    for char in unicodedata.normalize("NFC", " ".join(text.split())).translate(PLAIN):
        if unicodedata.category(char) in ("Cc", "Cf", "Mn", "Me"):
            continue  # nothing to see by itself
        if char > "\xff":
            parts = unicodedata.normalize("NFKD", char).translate(PLAIN)
            char = "".join(part for part in parts if unicodedata.category(part) != "Mn")
        (kept if char and max(char) <= "\xff" else lost).append(char)
    return " ".join("".join(kept).split()), "".join(lost)


def fits(text: str) -> bool:
    """Whether a CD can hold this name. Only accents that Latin-1 lacks may be dropped."""
    return not _plain(text)[1]


class Fate(Enum):
    SAME = "same"
    GIVEN = "given"  # the person wrote it
    WRITTEN = "written"  # the program changed it
    MISSING = "missing"  # a plain name, until somebody writes one


@dataclass(frozen=True)
class OnCd:
    """What the CD will say for one name."""

    text: str
    fate: Fate
    offered: str = ""  # what the program would write by itself, if it can tell
    plain: str = ""


def _same(name: str) -> bool:
    """Nothing but quotes, dashes and spaces may differ."""

    def bare(text: str) -> str:
        shown = (char for char in text if unicodedata.category(char) not in ("Cc", "Cf"))
        return " ".join(unicodedata.normalize("NFKC", "".join(shown).translate(MARKS)).split())

    kept, lost = _plain(name)
    return not lost and bare(kept) == bare(" ".join(name.split()))


def on_disc(name: str, other: str, plain: str, japanese: bool = False) -> OnCd:
    """The name, or the other one the person gave, or how it sounds, or a plain one."""
    if name.strip() and _same(name):
        return OnCd(_plain(name)[0], Fate.SAME)
    offered, lost = _plain(name)
    # "Happy ☺" can lose its drawing. A name that lost words would say something else.
    drawings = all(unicodedata.category(char).startswith("S") for char in lost)
    if not drawings or not any(char.isalnum() for char in offered):
        offered, lost = _plain(latin.read(name, japanese))
        offered = "" if lost else offered
    if fits(other) and _plain(other)[0]:
        return OnCd(_plain(other)[0], Fate.GIVEN, offered, plain)
    fate = Fate.WRITTEN if offered else Fate.MISSING
    return OnCd(offered or plain, fate, offered, plain)


def is_japanese(disc: Disc) -> bool:
    names = [name for track in disc.tracks for name in (track.title, track.artist)]
    return latin.is_japanese([disc.title, disc.artist, *names])


def song_title(disc: Disc, track: Track, number: int) -> OnCd:
    return on_disc(track.title, track.cd_title, f"Track {number}", is_japanese(disc))


def disc_title(disc: Disc) -> OnCd:
    return on_disc(disc.title, disc.cd_title, NO_TITLE, is_japanese(disc))


def artist(disc: Disc, name: str) -> OnCd:
    return on_disc(name, disc.cd_artists.get(name, ""), NO_ARTIST, is_japanese(disc))


def whole_names(disc: Disc) -> list[tuple[str, str]]:
    """Title and artist of the disc, then of each song, however long they are.

    Either every artist is empty or none is: cdrdao refuses a disc where only some are missing,
    and gives a song without a title the title of the disc.
    """
    artists = [
        artist(disc, track.artist).text if track.artist.strip() else "" for track in disc.chosen
    ]
    if disc.artist.strip():
        whole = artist(disc, disc.artist).text
    else:
        whole = MANY_ARTISTS if any(artists) else ""
    titles = [song_title(disc, track, number).text for number, track in enumerate(disc.chosen, 1)]
    other = NO_ARTIST if whole == MANY_ARTISTS else whole
    songs = zip(titles, (each or other for each in artists), strict=True)
    return [(disc_title(disc).text, whole), *songs]


def packs_for(names: list[tuple[str, str]]) -> int:
    """cdrdao puts 12 bytes in each pack, one column after the other. Three describe the others."""
    columns = (sum(len(name) + 1 for name in column) + 11 for column in zip(*names, strict=True))
    return sum(size // 12 for size in columns) + 3


def _cut(name: str, longest: int) -> str:
    return name if len(name) <= longest else name[: longest - 3].rstrip() + "..."


def _cut_all(names: list[tuple[str, str]], longest: int) -> list[tuple[str, str]]:
    return [(_cut(title, longest), _cut(artist, longest)) for title, artist in names]


def longest(disc: Disc) -> int:
    """How many letters a name can have, so that all of them fit on this disc."""
    names = whole_names(disc)
    limits = range(12, LONGEST + 1)  # 99 songs with names of 12 letters always fit
    return limits[
        bisect_right(limits, PACKS, lo=1, key=lambda each: packs_for(_cut_all(names, each))) - 1
    ]


def all_names(disc: Disc) -> list[tuple[str, str]]:
    """What the CD will say: the disc, then each song. Only the longest names are cut."""
    return _cut_all(whole_names(disc), longest(disc))


def told(disc: Disc, artists_shown: bool) -> tuple[list[str], list[str], list[str]]:
    """Where the CD will not say the name on the screen: changed, missing, and too long."""
    found = [disc_title(disc)]
    found += [song_title(disc, track, number) for number, track in enumerate(disc.chosen, 1)]
    artists = [disc.artist, *(track.artist for track in disc.chosen if artists_shown)]
    found += [artist(disc, name) for name in dict.fromkeys(artists) if name.strip()]
    written, missing = (
        [each.text for each in found if each.fate is fate] for fate in (Fate.WRITTEN, Fate.MISSING)
    )
    limit = longest(disc)
    return written, missing, [each.text for each in found if len(each.text) > limit]
