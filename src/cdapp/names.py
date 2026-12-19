"""Clean names for music whose tags say little: from the names of its files and folder."""

import re

NUMBER = r"(?:\d{1,2}-)?\d{1,3}"  # "03", or "1-03" in a set of two discs
DASH = re.compile(r"\s+[-–—]\s+")
EMPTY_TAG = re.compile(
    r"(audio ?track|track|pista|title|título)\s*\d+"
    r"|(unknown|various) (artist|album|title)|(artista|álbum|título) desconocido",
    re.I,
)
ADVERTS = re.compile(
    r"\s*[(\[][^()\[\]]*\b(official|oficial|lyrics?|letra|audio|hq|hd|mp3|flac|\d{3} ?kbps)\b"
    r"[^()\[\]]*[)\]]",
    re.I,
)
COPIES = re.compile(r"(\s*\(\d\)|\s+-\s+(copy|copia))$", re.I)
VERSIONS = re.compile(r"(?<=\w)[_-](v\d+|\d{3} ?kbps)$", re.I)
ATTEMPTS = re.compile(r"(?<=\w)[_-](final|master|copy|copia)$", re.I)
ABOUT_FILES = re.compile(
    r"\s*[(\[{][^()\[\]{}]*\b(\d{4}|flac|mp3|web|vinyl|lossless|\d{3} ?kbps)\b[^()\[\]{}]*[)\]}]",
    re.I,
)


def from_tag(value: str | None) -> str:
    """Nothing, if the tag only says that nobody filled it in."""
    text = " ".join((value or "").split())
    return "" if EMPTY_TAG.fullmatch(text) else text


def from_files(files: list[str], artists: list[str]) -> list[tuple[str, str]]:
    """Title and artist for each file name, knowing the artists that the tags told."""
    numbered = len(files) > 1 and all(re.match(NUMBER + r"\D", name) for name in files)
    rows = [_parts(name, numbered) for name in files]
    if len(rows) > 1 and _shared(rows):
        shared = rows[0][0]
        for row in rows:
            del row[0]
        while _shared(rows):  # the name of the record, after the artist
            for row in rows:
                del row[0]
        return [
            (_title(row), artist or _capital(shared))
            for row, artist in zip(rows, artists, strict=True)
        ]
    pairs = all(len(row) > 1 for row in rows)
    found = []
    for row, artist in zip(rows, artists, strict=True):
        if len(row) > 1 and (row[0].casefold() == artist.casefold() or (pairs and not artist)):
            artist = artist or _capital(row[0])
            del row[0]
        found.append((_title(row), artist))
    return found


def from_folder(name: str) -> tuple[str, str]:
    """Artist, if the folder tells it, and the name of the record."""
    parts = [part for part in DASH.split(_spaces(ABOUT_FILES.sub("", name))) if part]
    parts = [part for part in parts if not re.fullmatch(r"\d{4}", part)] or parts
    if len(parts) > 1:
        return _capital(parts[0]), _title(parts[1:])
    return "", _title(parts) if parts else name


def _shared(rows: list[list[str]]) -> bool:
    return all(len(row) > 1 and row[0].casefold() == rows[0][0].casefold() for row in rows)


def _parts(name: str, numbered: bool) -> list[str]:
    text = COPIES.sub("", ADVERTS.sub("", name.replace("%20", " "))).strip()
    text = VERSIONS.sub("", text)
    if " " in text or text.count("_") < 2:  # otherwise each underscore is a space
        text = ATTEMPTS.sub("", text)
    text = _spaces(text)
    # "99 Luftballons" keeps its number, unless every file begins with one.
    after = r"[\s.)-]+" if numbered else r"\s*[.)-]+\s*"
    rest = re.sub(rf"^{NUMBER}{after}", "", text)
    if re.search(r"\w", rest):
        text = rest
    *first, last = [part for part in DASH.split(text) if part] or [name]
    return [part for part in first if not re.fullmatch(NUMBER, part)] + [last]


def _spaces(text: str) -> str:
    return " ".join(text.replace("_", " ").split()).strip(" .-")


def _title(parts: list[str]) -> str:
    return _capital(" - ".join(parts))


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:] if text == text.lower() else text
