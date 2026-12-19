"""Reading the names of a finished disc, against cdrdao's way of printing them.

The lines around the packs were recorded from the real burner. The packs follow the encoder of
cdrdao and are printed as `CdrDriver.cc` does, because no disc with names had been burned yet.
"""

import json
import runpy
import sys
from pathlib import Path

import pytest
from test_cdtext import packs, song
from test_engine import DRIVE, NOT_READY, SCAN, Bench, recorded

from cdapp import audio, cdtext, readback
from cdapp.disc import Disc
from cdapp.record import NAMES

SCRIPT = Path(__file__).parents[1] / "scripts" / "read_names.py"


def printed(made):
    lines = [f"{p[:4].hex(' ')}: {p[4:16].hex(' ')}  CRC: {p[16:].hex(' ')}" for p in made]
    head = recorded("used").split("CD-TEXT writing")[0]
    return "\n".join([head, "CD-TEXT data len: 400", *lines, "Found CD-TEXT data.", 'TITLE "x"'])


@pytest.fixture
def disc():
    return Disc("Mercado de noche", "Ñandú", [song("一", "Ñandú"), song("El último 43", "Ana")])


def on_the_disc(disc):
    return packs(audio.layout_text([0] * len(disc.chosen), cdtext.all_names(disc)))


def test_the_check_number_is_the_one_of_the_standard():
    """From the example of Sony in libburn's description."""
    example = bytes.fromhex("88 00 23 00 01 0e 00 3f 02 12 00 00 00 00 00 00 12 00")
    assert readback.whole(example)
    assert not readback.whole(example[:-1] + b"\x01")


def test_the_names_come_back_as_asked(disc):
    good, lines = readback.compare(cdtext.all_names(disc), printed(on_the_disc(disc)))
    assert good
    assert lines[:3] == [
        "CD  same       Mercado de noche / Ñandú",
        " 1  same       Track 1 / Ñandú",
        " 2  same       El último 43 / Ana",
    ]
    assert lines[-1] == "The burner can read the names back, and all are the ones asked for."


def test_a_different_name_is_shown_with_both(disc):
    wanted = cdtext.all_names(disc)
    disc.tracks[1].title = "Other"
    good, lines = readback.compare(wanted, printed(on_the_disc(disc)))
    assert not good
    assert " 2  DIFFERENT  asked for: El último 43 / Ana" in lines
    assert "               on the disc: Other / Ana" in lines
    assert lines[-1] == "The burner reads names back, but 1 of 3 are different."


def test_damage_is_not_called_good(disc):
    made = on_the_disc(disc)
    made[0] = made[0][:-1] + bytes([made[0][-1] ^ 1])
    good, lines = readback.compare(cdtext.all_names(disc), printed(made))
    assert not good
    assert f"1 of {len(made)} pieces did not pass their check number." in lines


def test_silence_from_the_burner_does_not_blame_the_disc(disc):
    said = recorded("used") + "ERROR: Cannot read CD-TEXT data.\n"
    good, lines = readback.compare(cdtext.all_names(disc), said)
    assert not good
    assert "This does not say which" in lines[1]


def test_a_japanese_disc_from_a_shop_can_be_read():
    summary = bytes([0x80, 1, 1, 0]) + bytes(32)
    text = "東京".encode("cp932") + b"\0\0" + "雨".encode("cp932") + b"\0"
    made = [bytes([0x80, 0, 0, 0x80]) + text.ljust(12, b"\0") + b"\0\0"]
    made += [bytes([0x8F, n, 1 + n, 0]) + summary[n * 12 : n * 12 + 12] + b"\0\0" for n in (0, 1)]
    assert readback.names(made)[0][0] == "東京"


def keep(record, disc, text):
    record.write_text(text, encoding="utf-8")
    names = record.with_suffix(NAMES)
    names.write_text(json.dumps(cdtext.all_names(disc)), encoding="ascii")


@pytest.fixture
def script(tmp_path, disc, monkeypatch):
    """The real script, with the fake cdrdao and the record of a burn."""
    bench = Bench(tmp_path, disc)
    monkeypatch.setattr("cdapp.programs.shutil.which", lambda _name: None)
    record = tmp_path / "2026-12-19 20.15.00.000.txt"
    keep(record, disc, "Writing finished successfully.\n")
    main = runpy.run_path(str(SCRIPT))["main"]

    def run(answer, *arguments):
        bench.script = {"scanbus": [[0, SCAN]], "drive-info": [[0, DRIVE]], "cdtext": [answer]}
        bench.save_script()
        monkeypatch.setattr(sys.stdout, "reconfigure", lambda **_: None, raising=False)
        return main([*map(str, arguments or [record])], bench.job.tools)

    run.bench, run.record = bench, record
    return run


def test_the_script_only_reads(script, disc, capsys):
    assert script([0, printed(on_the_disc(disc))]) == 0
    said = capsys.readouterr().out
    assert "Reading the disc in E: ASUS SDRW-08U7M-U. Nothing is written." in said
    assert "the burn of 2026-12-19 20.15." in said
    assert " 2  same       El último 43 / Ana" in said
    assert script.bench.verbs == ["scanbus", "drive-info", "cdtext"]
    assert script.bench.calls[-1] == [
        *("cdtext", "--device", "E:", "--driver", "generic-mmc", "-v", "4")
    ]


def test_the_script_without_a_disc(script, capsys):
    assert script([1, NOT_READY]) == 2
    assert "Is the finished CD in the burner?" in capsys.readouterr().out


def test_the_newest_finished_burn_is_compared(script, disc, tmp_path):
    for name, end in (("2026-12-18 10.00.00.000", "ok"), ("2026-12-20 10.00.00.000", "broken")):
        keep(tmp_path / f"{name}.txt", disc, "Writing finished successfully." * (end == "ok"))
    (tmp_path / "2026-12-21 10.00.00.000.txt").write_text("Writing finished successfully.")
    assert readback.last_burn(tmp_path) == script.record
