"""What the CD itself will say, down to the bytes."""

import binascii
import re
import unicodedata
from pathlib import Path

import pytest

from cdapp import audio, cdtext, readback
from cdapp.disc import Disc, Source, Track

ROOT = Path(__file__).parents[1]


def song(title, artist="Ana", **more):
    return Track(Path(f"{title}.flac"), 60, title, artist, Source("flac", 44100, 2, 16), **more)


@pytest.mark.parametrize(
    ("name", "written"),
    [
        ("Ñandú  \n café", "Ñandú café"),
        ("e\u0301", "é"),
        ("Łódź “x”… it’s – ő", 'Lódz "x"... it\'s - o'),
        ("Trần Đức", "Tran Duc"),
        ("Ｔｒａｃｋ～", "Track~"),
        ("\u200eLeft\ufeff", "Left"),
        ("¿Qué?", "¿Qué?"),
        ("AC⧸DC ∕ TNT ꞉ 1＂ ∗", 'AC/DC / TNT : 1" *'),  # file names cannot have the usual ones
    ],
)
def test_latin_names_are_written_in_plain_latin_letters(name, written):
    assert cdtext.fits(name)
    assert cdtext.on_disc(name, "", "Track 1").text == written


def test_what_nobody_can_see_is_not_a_change():
    for name in ("Río\u200b", " Río \x07", "Río \u200b\x07 ", "AC⧸DC"):
        assert cdtext.on_disc(name, "", "Track 1").fate is cdtext.Fate.SAME


@pytest.mark.parametrize(
    "name",
    [
        "静かな風景",
        "メトロノーム",
        "ﾒﾄﾛ",
        "שלום",
        "سلام",
        "สวัสดี",
        "नमस्ते",
    ]
    + ["君が好き (Live)", "Live in 東京", "★ ☆", "\U0001f3b5"],
)
def test_a_name_that_cannot_be_read_is_replaced_whole(name):
    assert not cdtext.fits(name)
    assert cdtext.on_disc(name, "", "Track 7").text == "Track 7"
    assert cdtext.on_disc(name, "Other name", "Track 7").text == "Other name"
    assert cdtext.on_disc(name, "別の名前", "Track 7").text == "Track 7"
    assert cdtext.on_disc(name, "  ", "Track 7").text == "Track 7"


def test_a_name_may_lose_its_drawings_but_the_person_is_told():
    assert not cdtext.fits("Happy 😊 day")
    assert cdtext.on_disc("Happy 😊 day", "", "Track 1").text == "Happy day"


def test_a_question_mark_is_only_written_when_the_name_has_one():
    everything = "".join(map(chr, [*range(0x20, 0xD800, 7), *range(0x1F300, 0x1F700, 3)]))
    for char in everything:
        if "?" in unicodedata.normalize("NFKD", char):
            continue  # it is one, in another shape
        assert "?" not in cdtext.on_disc(char, "", "Track 1").text


def test_every_song_has_a_title_and_an_artist():
    """cdrdao would give a nameless song the title of the disc, or refuse the disc."""
    disc = Disc("", "", [song("", ""), song("東京", "椎名林檎"), song("C", "")])
    assert cdtext.all_names(disc) == [
        ("Music CD", "Various artists"),
        ("Track 1", "Unknown artist"),
        ("Track 2", "Unknown artist"),
        ("C", "Unknown artist"),
    ]
    disc.cd_artists["椎名林檎"], disc.tracks[1].cd_title = "Sheena Ringo", "Tokyo"
    assert cdtext.all_names(disc)[2] == ("Tokyo", "Sheena Ringo")


def test_without_any_artist_none_is_invented():
    names = cdtext.all_names(Disc("D", "", [song("A", ""), song("B", "")]))
    assert {artist for _, artist in names} == {""}


def test_the_number_is_the_place_on_the_cd():
    disc = Disc("D", "A", [song("一"), song("B", included=False), song("三")])
    assert [title for title, _ in cdtext.all_names(disc)] == ["D", "Track 1", "Track 2"]


def packs_of(disc):
    return packs(audio.layout_text([0] * len(disc.chosen), cdtext.all_names(disc)))


def test_names_that_fit_are_not_touched():
    disc = Disc("D", "A", [song(f"Song {n}") for n in range(99)])
    assert cdtext.longest(disc) == cdtext.LONGEST
    assert cdtext.all_names(disc)[99] == ("Song 98", "Ana")


def test_when_all_the_names_do_not_fit_only_the_longest_are_cut():
    """Before, one long name left the whole disc without names."""
    titles = ["Short", "x" * 300, "Another one"] * 33
    disc = Disc("D", "A", [song(title) for title in titles])
    names = [title for title, _ in cdtext.all_names(disc)][1:]
    longest = cdtext.longest(disc)
    assert names[::3] == ["Short"] * 33 and names[2::3] == ["Another one"] * 33
    assert set(names[1::3]) == {"x" * (longest - 3) + "..."}
    made = packs_of(disc)
    assert cdtext.PACKS - 12 < len(made) <= cdtext.PACKS
    assert [title for title, _ in readback.names(made)][1:] == names


def test_one_endless_name_is_cut_even_if_there_is_room():
    disc = Disc("D", "A", [song("word " * 100)])
    (title, _) = cdtext.all_names(disc)[1]
    assert len(title) <= 160 and title.endswith("...")


def test_the_worst_disc_still_has_names():
    disc = Disc("D" * 999, "A" * 999, [song("x" * 999, f"{n}" * 999) for n in range(99)])
    assert len(packs_of(disc)) <= cdtext.PACKS
    assert cdtext.longest(disc) >= 12


# The bytes. cdrdao shows them only while it burns, so this follows dao/CdTextEncoder.cc (1.2.6).


def stored(layout: str, field: str) -> list[bytes]:
    """The text of each item as trackdb/TocParser.g reads it: \\ooo is a byte, then one zero."""
    return [
        re.sub(rb"\\([0-7]{3})", lambda octal: bytes([int(octal[1], 8)]), raw.encode("ascii"))
        + b"\0"
        for raw in re.findall(rf'^{field} "(.*)"$', layout, re.M)
    ]


def packs(layout: str) -> list[bytes]:
    """CdTextEncoder: buildPacks, encodeCdTextItem and buildSizeInfoPacks, for one language."""
    made: list[bytearray] = []
    counts = [0] * 16
    for kind, field in ((0x80, "TITLE"), (0x81, "PERFORMER")):
        used = 12
        for track, data in enumerate(stored(layout, field)):
            at = 0
            while at < len(data):
                if used == 12:
                    made.append(bytearray([kind, track, len(made) % 256, min(at, 15)]))
                    counts[kind - 0x80] = min(counts[kind - 0x80] + 1, 255)
                    used = 0
                piece = data[at : at + 12 - used]
                made[-1] += piece
                at, used = at + len(piece), used + len(piece)
        if made:
            made[-1] += bytes(16 - len(made[-1]))
    counts[15] = 3
    tracks, english = layout.count("TRACK AUDIO"), 9
    last = min(len(made) + 2, 255)
    size = bytes([0, 1, tracks, 0, *counts, last, *[0] * 7, english, *[0] * 7])
    for part in range(3):
        made.append(bytearray([0x8F, part, len(made) % 256, 0]) + size[part * 12 : part * 12 + 12])
    return [bytes(pack) + (binascii.crc_hqx(pack, 0) ^ 0xFFFF).to_bytes(2, "big") for pack in made]


def test_a_player_reads_back_each_name_in_its_place():
    disc = Disc(
        "a long album name about the rain on the roofs",
        "Ana",
        [song("静かな風景"), song("時計の発明", cd_title='Say "\\101"'), song("echo+delay")]
        + [song("Ñandú café"), song("C"), song("Who’s")],
    )
    layout = audio.layout_text([0, 400, 800, 1200, 1600, 2000], cdtext.all_names(disc))
    assert layout.isascii()
    written = packs(layout)
    assert [pack[2] for pack in written] == list(range(len(written)))
    assert all(pack[3] < 16 for pack in written), "one language, of single bytes"
    titles, artists = zip(*readback.names(written), strict=True)
    assert [*titles] == [
        disc.title,
        "Shizuka na fuukei",
        'Say "\\101"',
        "echo+delay",
        "Ñandú café",
        "C",
    ] + ["Who's"]
    assert [*artists] == ["Ana"] * 7


def test_the_room_is_counted_as_cdrdao_fills_it():
    for length in range(1, 40):
        disc = Disc("D" * length, "A", [song("x" * (length + n), "y" * n) for n in range(1, 60)])
        assert cdtext.packs_for(cdtext.all_names(disc)) == len(packs_of(disc)) <= cdtext.PACKS


def test_the_version_that_was_studied_is_the_one_in_use():
    """The note about Japanese names is about this one."""
    assert "1.2.6" in (ROOT / "docs" / "names.md").read_text(encoding="utf-8")
