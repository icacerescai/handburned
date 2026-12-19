"""Answers of the drive, byte by byte, and what cdrdao prints."""

import pytest

from cdapp.cdrdao import blank, choose_speed, devices, sent
from cdapp.hardware import parse_speeds, parse_toc


def speeds(*descriptors):
    body = b"".join(
        bytes(4) + last.to_bytes(4, "big") + bytes(4) + speed.to_bytes(4, "big")
        for last, speed in descriptors
    )
    return (len(body) + 4).to_bytes(4, "big") + bytes(4) + body


def test_writing_speeds_are_read_in_order():
    assert parse_speeds(speeds((359844, 4234), (359844, 1764), (359844, 2822))) == [10, 16, 24]


def test_the_speeds_of_an_empty_drive_are_for_dvds_and_do_not_count():
    # What the ASUS said with no disc in it: 2298496 frames and 11080 kB/s.
    assert parse_speeds(speeds((0x231280, 11080))) == []


def test_a_cut_answer_gives_no_invented_speed():
    assert parse_speeds(speeds((359844, 4234), (359844, 1764))[:-3]) == [24]
    assert parse_speeds(b"") == []


@pytest.mark.parametrize(
    ("offered", "chosen"),
    [
        ([10, 16, 24], 16),
        ([16, 24, 32, 40, 48], 24),
        ([24, 40, 52], 24),
        ([4, 8], 8),
        ([32, 48], 32),
        ([24, 32], 24),
        ([], None),
    ],
)
def test_the_speed_comes_from_what_is_offered(offered, chosen):
    assert choose_speed(offered) == chosen


def toc(*frames, end):
    entries = [(number, at) for number, at in enumerate(frames, 1)] + [(0xAA, end)]
    body = b"".join(
        bytes([0, 0x10, number, 0, 0, *((at + 150) // n % m for n, m in PARTS)])
        for number, at in entries
    )
    return (len(body) + 2).to_bytes(2, "big") + bytes([1, len(frames)]) + body


PARTS = ((4500, 100), (75, 60), (1, 75))


def test_the_table_of_contents():
    assert parse_toc(toc(0, 16050, 30123, end=200000)) == ([0, 16050, 30123], 200000)


@pytest.mark.parametrize(
    "data", [b"", toc(0, 100, end=200)[:-4], toc(0, 100, end=200).replace(b"\xaa", b"\x07")]
)
def test_a_damaged_table_of_contents_is_not_believed(data):
    with pytest.raises(ValueError):
        parse_toc(data)


def test_no_drives():
    assert devices("\n") == []


def test_only_the_music_counts_as_sent():
    assert sent("Wrote 27 of 27 MB.") is None
    assert sent("Wrote 229 of 458 MB (Buffers 100%  99%).") == 0.5
    assert sent("Wrote 0 of 0 MB (Buffer 100%).") is None


def test_an_unreadable_answer_is_not_a_blank_disc():
    assert blank("CD-R empty : perhaps") is None
