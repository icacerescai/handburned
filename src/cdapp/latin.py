"""Read a name in another script and write it in Latin letters, as it sounds.

A reading is a guess. In a test with 44 Japanese titles about one in five was not the usual one, and
far larger dictionaries did little better. So it is only offered, and the person is told. Scripts
that leave their vowels out, and Chinese, are not guessed at all.
"""

import re
import unicodedata
from functools import cache

from anyascii import anyascii

KANA = re.compile(r"[ぁ-ゖァ-ヺｦ-ﾝ]")
JAPANESE = ("HIRAGANA", "KATAKANA", "CJK UNIFIED", "IDEOGRAPHIC ITERATION")
SOUNDED = ("CYRILLIC", "GREEK", "HANGUL", "ARMENIAN", "GEORGIAN")  # they write their vowels
PARTICLES = {"は": "wa", "へ": "e", "を": "o", "では": "dewa", "には": "niwa", "とは": "towa"}
WHOLE = {"こんにちは": "konnichiwa", "こんばんは": "konbanwa"}
ENDINGS = {"て", "た", "う"}  # cut off from their verb


def is_japanese(names: list[str]) -> bool:
    """Kanji alone could be Chinese. Kana anywhere among the names of a disc settle it."""
    return any(KANA.search(name) for name in names)


@cache
def _reader():
    import pykakasi  # it would make every start slower, and few people need it

    return pykakasi.kakasi()  # loading its words takes a third of a second


@cache
def read(name: str, japanese: bool) -> str:
    """The name as it sounds, or nothing if it cannot be read well."""
    text = unicodedata.normalize("NFKC", name)
    scripts = {_script(char) for char in text if char > "\xff" and char.isalpha()}
    if None in scripts or ("japanese" in scripts and not japanese):
        return ""
    if "japanese" in scripts:
        text = _japanese(text)
    if "sounded" in scripts:
        text = _sounded(text)
    return text[:1].upper() + text[1:]


def _script(char: str) -> str | None:
    name = unicodedata.name(char, "")
    if name.startswith(JAPANESE):
        return "japanese"
    if name.startswith(SOUNDED):
        return "sounded"
    return "latin" if name.startswith("LATIN") else None


def _japanese(text: str) -> str:
    out = ""
    for part in _reader().convert(text):
        written, sound = part["orig"], part["hepburn"]
        if written.strip() and not sound.strip():
            return ""  # a character that Japanese does not use
        if out:
            sound = PARTICLES.get(written, sound)
        elif written == "君":
            sound = "kimi"  # "kun" only follows a name
        sound = WHOLE.get(written, sound)
        joined = written in ENDINGS or not written[0].isalnum() and written[0] not in "(「『["
        if out and not joined and out[-1] not in " ([\"'·・/-":
            out += " "
        out += sound
    return out


def _sounded(text: str) -> str:
    """anyascii writes each Korean syllable with a capital, and its one letter for r and l as L."""

    def word(found: re.Match) -> str:
        sound = re.sub(r"(?<=[aeiouy])L(?=[aeiouyw])", "r", anyascii(found[0]))
        return sound.lower()

    text = re.sub(r"[가-힣]+", word, text)
    return "".join(anyascii(char) if _script(char) == "sounded" else char for char in text)
