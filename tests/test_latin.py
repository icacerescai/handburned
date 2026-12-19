"""Names in other scripts, written as they sound."""

import pytest
from test_cdtext import song

from cdapp import cdtext
from cdapp.disc import Disc


def titles(*names, **disc):
    made = Disc(disc.get("title", "D"), disc.get("artist", "A"), [song(name) for name in names])
    return [title for title, _ in cdtext.all_names(made)][1:]


@pytest.mark.parametrize(
    ("name", "written"),
    [
        ("静かな風景", "Shizuka na fuukei"),
        ("時計の発明", "Tokei no hatsumei"),
        ("メトロノーム", "Metoronoomu"),
        ("ﾒﾄﾛﾉｰﾑ", "Metoronoomu"),
        ("君は天使", "Kimi wa tenshi"),
        ("上を向いて歩こう", "Ue o muite arukou"),
        ("夢の中へ", "Yume no naka e"),
        ("さよなら！", "Sayonara!"),
        ("夏の花 (Live)", "Natsu no hana (Live)"),
        ("Группа крови", "Gruppa krovi"),
        ("Καλημέρα κόσμε", "Kalimera kosme"),
        ("사랑해요 그대", "Saranghaeyo geudae"),
    ],
)
def test_a_name_in_another_script_is_written_as_it_sounds(name, written):
    assert titles(name) == [written]


def test_a_wrong_reading_is_still_possible():
    """It should be "Mukougishi". That is why the person is asked to check."""
    assert titles("むこう岸の夢") == ["Mukou kishi no yume"]


def test_chinese_is_not_read_as_if_it_were_japanese():
    assert titles("東京", "青花瓷") == ["Track 1", "Track 2"]
    assert titles("東京", "メトロ") == ["Toukyou", "Metoro"]  # kana tell that it is Japanese
    assert titles("東京", title="うた") == ["Toukyou"]


@pytest.mark.parametrize("name", ["שלום", "سلام", "สวัสดี", "नमस्ते", "★", "东の中へ"])
def test_what_cannot_be_read_well_is_not_guessed(name):
    assert titles(name) == ["Track 1"]


def test_the_name_the_person_writes_is_the_one_that_counts():
    disc = Disc("D", "山田さくら", [song("メトロノーム", "山田さくら", cd_title="Metronome")])
    assert cdtext.all_names(disc)[1] == ("Metronome", "Yamada sakura")
    disc.cd_artists["山田さくら"] = "Sakura Yamada"
    assert cdtext.all_names(disc) == [("D", "Sakura Yamada"), ("Metronome", "Sakura Yamada")]


def test_only_names_that_change_are_told():
    disc = Disc("It’s “D”…", "Ñandú", [song(name, "Ñandú") for name in ("Café", "Ａ – B", "C")])
    assert cdtext.told(disc, True) == ([], [], [])
    disc.tracks = [song(name, "Ñandú") for name in ("Đức", "メトロ", "שלום", " ", "Happy ☺")]
    written, missing, _ = cdtext.told(disc, True)
    assert written == ["Duc", "Metoro", "Happy"]
    assert missing == ["Track 3", "Track 4"]
    disc.tracks[2].cd_title = "Shalom"
    disc.tracks[1].included = False
    assert cdtext.told(disc, True) == (["Duc", "Happy"], ["Track 3"], [])
