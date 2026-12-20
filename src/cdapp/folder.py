"""Read a folder of music into a Disc. It never writes to the folder."""

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from enum import Enum
from pathlib import Path

from . import names
from .disc import MAX_TRACKS, Disc, Source, Track
from .programs import ProgramFailed, ask, find, reading

AUDIO = {".flac", ".wav", ".aiff", ".aif", ".alac", ".m4a", ".mp3", ".aac", ".ogg", ".opus", ".wma"}
STREAM = "codec_name,sample_rate,channels,bits_per_sample,bits_per_raw_sample"
AT_ONCE = 4  # songs read at the same time
ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000  # offline, recall on open, recall on data access


class Trouble(Enum):
    EMPTY = "empty"
    NESTED = "nested"
    TOO_MANY = "too_many"
    ONLINE = "online"
    UNREADABLE = "unreadable"
    NO_READER = "no_reader"


class FolderError(Exception):
    def __init__(self, trouble: Trouble, name: str = ""):
        super().__init__(trouble.value, name)
        self.trouble, self.name = trouble, name


def natural(name: str) -> list[tuple[int, int, str]]:
    return [
        (0, int(part), "") if part.isdecimal() else (1, 0, part.casefold())
        for part in re.split(r"(\d+)", name)
        if part
    ]


def _number(value: str | None) -> int | None:
    match = re.match(r"\s*(\d+)", value or "")
    return int(match[1]) if match else None


def _shared(values: list[str | None]) -> str:
    """What most of the songs say. One song does not speak for a mixed folder."""
    known = Counter(filter(None, map(names.from_tag, values)))
    value, times = known.most_common(1)[0] if known else ("", 0)
    return value if len(known) == 1 or times * 2 > len(values) else ""


def in_order(found: list[tuple[Path, dict]]) -> list[tuple[Path, dict]]:
    """Track numbers decide when every file has a different one, otherwise file names do.

    In a mixed folder the numbers belong to other records, so file names decide there too.
    """
    albums = [tags.get("album") for _, tags in found]
    if any(albums) and not _shared(albums):
        return sorted(found, key=lambda item: natural(item[0].name))
    keys = [(_number(tags.get("disc")) or 1, _number(tags.get("track"))) for _, tags in found]
    if all(track for _, track in keys) and len(set(keys)) == len(keys):
        return [item for _, item in sorted(zip(keys, found, strict=True), key=lambda p: p[0])]
    return sorted(found, key=lambda item: natural(item[0].name))


def _probe(path: Path, reader: str) -> tuple[float, dict, Source]:
    command = [reader, "-v", "warning", "-select_streams", "a:0", "-of", "json", "-show_entries"]
    command += [f"format=duration:format_tags:stream={STREAM}:stream_tags", *reading(path)]
    try:
        said, warned = ask(command)
        data = json.loads(said)
        stream = data["streams"][0]
        tags = {**data["format"].get("tags", {}), **stream.get("tags", {})}
        if b"Estimating duration" in warned or "duration" not in data["format"]:
            seconds = _measure(path, reader)
        else:
            seconds = float(data["format"]["duration"])
        bits = int(stream.get("bits_per_raw_sample") or stream.get("bits_per_sample") or 0)
        rate, channels = int(stream["sample_rate"]), int(stream["channels"])
        streamed = b"Ignoring maximum wav data size" in warned
        source = Source(stream["codec_name"], rate, channels, bits, streamed)
    except (ProgramFailed, ValueError, KeyError, IndexError) as error:
        raise FolderError(Trouble.UNREADABLE, path.name) from error
    tags = {key.lower(): str(value).strip() for key, value in tags.items()}
    if any("\ufffd" in value for value in tags.values()):
        tags |= _oldest_tags(path)
    return seconds, tags, source


def _oldest_tags(path: Path) -> dict:
    """ID3v1, at the end of an MP3. It does not say its alphabet, and ffprobe expects UTF-8."""
    with path.open("rb") as file:
        file.seek(max(0, path.stat().st_size - 128))
        end = file.read()
    if not end.startswith(b"TAG"):
        return {}
    places = {"title": end[3:33], "artist": end[33:63], "album": end[63:93]}
    return {
        key: value.split(b"\0")[0].decode("cp1252", "replace").strip()
        for key, value in places.items()
    }


def _measure(path: Path, reader: str) -> float:
    """Add up all the pieces of a song that does not say how long it is."""
    command = [reader, "-v", "error", "-select_streams", "a:0", "-of", "csv=p=0"]
    command += ["-show_entries", "packet=duration_time", *reading(path)]
    said, _ = ask(command)
    return sum(map(float, re.findall(rb"^[\d.]+", said, re.M)))


def read_folder(folder: Path) -> Disc:
    entries = list(folder.iterdir())
    files = [
        # A Mac leaves a "._" file beside each song, with the same name and no music.
        p
        for p in entries
        if p.suffix.lower() in AUDIO and not p.name.startswith("._") and p.is_file()
    ]
    if not files:
        inner = (child for p in entries if p.is_dir() for child in p.iterdir())
        nested = any(child.suffix.lower() in AUDIO for child in inner)
        raise FolderError(Trouble.NESTED if nested else Trouble.EMPTY)
    if len(files) > MAX_TRACKS:
        raise FolderError(Trouble.TOO_MANY)
    for path in files:
        if not _here(path):
            raise FolderError(Trouble.ONLINE, path.name)
    reader = find("ffprobe")
    if not reader:
        raise FolderError(Trouble.NO_READER)
    seconds, sources, found = {}, {}, []
    with ThreadPoolExecutor(AT_ONCE) as several:
        told = several.map(lambda path: _probe(path, reader), files)
        for path, (length, tags, source) in zip(files, told, strict=True):
            seconds[path], sources[path] = length, source
            found.append((path, tags))
    found = in_order(found)
    artists = [names.from_tag(tags.get("artist")) for _, tags in found]
    guessed = names.from_files([path.stem for path, _ in found], artists)
    tracks = [
        Track(
            path,
            seconds[path],
            names.from_tag(tags.get("title")) or title,
            artist,
            sources[path],
        )
        for (path, tags), (title, artist) in zip(found, guessed, strict=True)
    ]
    album, album_artist = (
        _shared([tags.get(tag) for _, tags in found]) for tag in ("album", "album_artist")
    )
    artist, title = names.from_folder(folder.name)
    if len({track.artist for track in tracks}) == 1:
        artist = tracks[0].artist or artist
    return Disc(
        album or title,
        album_artist or artist,
        tracks,
    )


def _here(path: Path) -> bool:
    """On this PC, and not only stored online."""
    return not getattr(path.stat(), "st_file_attributes", 0) & ONLINE_ONLY
