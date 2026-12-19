"""What goes on the disc. Anything that can fill a Disc can be burned."""

from dataclasses import dataclass, field
from math import sqrt
from pathlib import Path

CAPACITY = 79 * 60 + 57  # seconds on a common 80-minute blank
MAX_TRACKS = 99
SHORTEST = 4.0  # seconds; the CD standard allows no shorter song

# Millimetres from the centre, as on a real CD.
HOLE, HUB, MIRROR, FIRST, LAST, EDGE = 7.5, 18.0, 22.5, 25.0, 58.0, 60.0

LOSSLESS = {"flac", "alac", "wmalossless"}
NAMES = {"mp3": "MP3", "aac": "AAC", "vorbis": "Ogg Vorbis", "opus": "Opus"}


@dataclass(frozen=True)
class Source:
    """How the music is stored in the person's file."""

    codec: str
    rate: int
    channels: int
    bits: int  # 0 when the format has no fixed number of bits
    streamed: bool = False  # a WAV that was recorded without knowing its length

    @property
    def lossless(self) -> bool:
        return self.codec in LOSSLESS or self.codec.startswith("pcm_")

    @property
    def exact(self) -> bool:
        """Already what a CD holds, so every sample can be copied as it is."""
        cd_like = self.rate == 44100 and self.bits == 16 and self.channels in (1, 2)
        return self.lossless and cd_like

    @property
    def name(self) -> str:
        family = self.codec.split("_")[0]  # wmav2 is written together
        family = "wma" if family.startswith("wma") else family
        return NAMES.get(family, family.upper())


@dataclass
class Track:
    path: Path
    seconds: float
    title: str
    artist: str
    source: Source
    included: bool = True
    cd_title: str = ""  # for the CD, when it cannot hold the title


@dataclass
class Disc:
    title: str
    artist: str
    tracks: list[Track] = field(default_factory=list)
    cover: bytes | None = field(default=None, repr=False)  # the picture file, if there is one
    cd_title: str = ""
    cd_artists: dict[str, str] = field(default_factory=dict)  # another name for each artist

    @property
    def chosen(self) -> list[Track]:
        return [track for track in self.tracks if track.included]

    @property
    def various(self) -> bool:
        """Some song is by somebody else, so each song shows its artist."""
        return any(track.artist not in ("", self.artist) for track in self.tracks)

    @property
    def seconds(self) -> float:
        return sum(track.seconds for track in self.chosen)

    @property
    def excess(self) -> float:
        return max(0.0, self.seconds - CAPACITY)

    @property
    def ready(self) -> bool:
        return bool(self.chosen) and not self.excess

    def bounds(self) -> list[float]:
        """Start of every chosen track, then the end of the last one."""
        marks = [0.0]
        for track in self.chosen:
            marks.append(marks[-1] + track.seconds)
        return marks

    def move(self, start: int, end: int) -> None:
        self.tracks.insert(end, self.tracks.pop(start))


def radius_at(seconds: float) -> float:
    """Where the laser is after this much music. Equal time covers equal area."""
    return sqrt(FIRST**2 + (LAST**2 - FIRST**2) * seconds / CAPACITY)
