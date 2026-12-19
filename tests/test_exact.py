"""Comparing a finished disc with its folder, on an invented disc that answers as Windows does."""

import hashlib
import json
import runpy
import struct
import subprocess
import sys
from array import array
from pathlib import Path
from random import Random

import pytest
from test_audio import ffmpeg, write
from test_folder import needs_tools

from cdapp import audio, exact, hardware, plugged
from cdapp.folder import read_folder
from cdapp.programs import Runner, find

SCRIPT = Path(__file__).parents[1] / "scripts" / "compare_disc.py"
pytestmark = needs_tools


def noise(seconds, seed, rate=44100):
    """No part of it is like another, as in music."""
    data = array("h", Random(seed).randbytes(int(seconds * rate) * 4))
    return array("h", (value // 4 for value in data))


class FakeDrive:
    def __init__(self, sound: bytes, starts: list[int]):
        self.sound, self.starts = bytearray(sound), starts
        self.codes = set()
        self.slow, self.bad = {}, set()  # sectors that fail some times, or always

    def ask(self, device, code, data=b"", size=2048, access=None):
        assert device == "E:"
        self.codes.add(code)
        end = len(self.sound) // exact.SECTOR
        if code == hardware.READ_TOC:
            marks = [*enumerate(self.starts, 1), (0xAA, end)]
            entries = b"".join(
                bytes([0, 0, n, 0, 0, (at + 150) // 4500, (at + 150) // 75 % 60, (at + 150) % 75])
                for n, at in marks
            )
            return bytes([0, 0, 1, len(self.starts)]) + entries
        assert code == hardware.RAW_READ
        place, count, mode = struct.unpack("<qII", data)
        assert place % 2048 == 0 and mode == 2 and size == count * exact.SECTOR <= 1 << 16
        first = place // 2048
        for sector in range(first, first + count):
            if sector in self.bad:
                raise OSError(0, "", None, 23)
            if self.slow.get(sector):
                self.slow[sector] -= 1
                raise OSError(0, "", None, 1117)
        return bytes(self.sound[first * exact.SECTOR : (first + count) * exact.SECTOR])


@pytest.fixture
def folder(tmp_path):
    made = tmp_path / "Secret Album"
    made.mkdir()
    write(made / "1 Hidden Name.wav", noise(5.003, 1))
    write(made / "2 Other Name.wav", noise(4.501, 2))
    return made


@pytest.fixture
def burn(tmp_path, monkeypatch):
    def burned(folder, offset=0):
        work = tmp_path / "burn"
        work.mkdir()
        quiet = [lambda told: None] * 2
        master = audio.prepare(read_folder(folder), find("ffmpeg"), Runner(work), *quiet)
        sound = (work / "master.wav").read_bytes()[exact.WAV_HEADER :]
        moved = bytes(abs(offset) * 4)
        if offset > 0:
            sound = moved + sound[: -offset * 4]
        elif offset < 0:
            sound = sound[-offset * 4 :] + moved
        drive = FakeDrive(sound, master.starts)
        monkeypatch.setattr(hardware, "_ask", drive.ask)
        monkeypatch.setattr(plugged, "letters", lambda: ["E:"])
        monkeypatch.setattr(plugged, "cdrdao_at_work", lambda: False)
        return drive

    return burned


def script(*arguments):
    return runpy.run_path(str(SCRIPT))["main"]([str(each) for each in arguments])


def seen(folder):
    return {
        p.name: (hashlib.md5(p.read_bytes()).digest(), p.stat().st_mtime_ns)
        for p in folder.iterdir()
    }


def test_an_equal_disc_is_proved_equal(folder, burn, tmp_path, capsys):
    drive, before = burn(folder), seen(folder)
    target = tmp_path / "result.json"
    assert script(folder, "--json", target) == 0
    said = capsys.readouterr().out
    assert "All the samples compared are equal." in said
    assert "Copied: 1, 2." in said
    assert "Converted" not in said and "Decoded" not in said

    result = json.loads(target.read_text())
    assert result["equal"] and result["offset"] == 0 and result["not_compared"] == 0
    assert sum(song["samples_compared"] for song in result["songs"]) * 4 == len(drive.sound)
    assert [song["samples_different"] for song in result["songs"]] == [0, 0]
    assert {song["compared_with"] for song in result["songs"]} == {"file"}
    assert seen(folder) == before
    assert drive.codes == {hardware.READ_TOC, hardware.RAW_READ}  # it only read


def test_the_results_hold_one_millisecond_and_no_names(folder, burn, tmp_path, capsys):
    burn(folder)
    target = tmp_path / "result.json"
    script(folder, "--json", target)
    text, said = target.read_text(), capsys.readouterr().out
    for private in ("Secret", "Hidden", "Other Name", str(tmp_path), tmp_path.name):
        assert private not in text
        assert private not in said
    sound = json.loads(text)["window"]
    assert sound["before"] == sound["disc"]
    assert {len(side) for side in sound["disc"].values()} == {exact.WINDOW}
    assert any(sound["disc"]["left"])

    data = noise(5.003, 1)  # the samples are the ones in the file, at the place it says
    at = round(sound["second"] * 44100)
    assert any(
        data[2 * first : 2 * (first + exact.WINDOW) : 2].tolist() == sound["before"]["left"]
        for first in range(at - 5, at + 6)
    )


@pytest.mark.parametrize("offset", [30, -12, 1858])
def test_a_drive_that_moves_the_music_is_told(folder, burn, tmp_path, offset, capsys):
    burn(folder, offset)
    target = tmp_path / "result.json"
    assert script(folder, "--json", target) == 0
    result = json.loads(target.read_text())
    assert result["offset"] == offset
    assert result["not_compared"] == abs(offset)
    assert result["window"]["before"] == result["window"]["disc"]
    assert f"not compared: {abs(offset):,}." in capsys.readouterr().out


def test_one_changed_sample_is_found_in_its_song(folder, burn, tmp_path, capsys):
    drive = burn(folder, 30)
    drive.sound[(drive.starts[1] + 10) * exact.SECTOR] ^= 1
    target = tmp_path / "result.json"
    assert script(folder, "--json", target) == 1
    result = json.loads(target.read_text())
    assert [song["samples_different"] for song in result["songs"]] == [0, 1]
    assert not result["equal"]
    said = capsys.readouterr().out
    assert "Samples that are different: 1." in said
    assert "are equal" not in said


def test_sectors_that_need_another_try_are_counted(folder, burn, tmp_path):
    drive = burn(folder)
    drive.slow[30] = 2  # once with its neighbours and once alone
    target = tmp_path / "result.json"
    assert script(folder, "--json", target) == 0
    songs = json.loads(target.read_text())["songs"]
    assert [song["sectors_read_again"] for song in songs] == [exact.AT_ONCE, 0]


def test_a_sector_that_cannot_be_read_is_not_called_equal(folder, burn, tmp_path, capsys):
    drive = burn(folder)
    drive.bad.add(40)
    target = tmp_path / "result.json"
    assert script(folder, "--json", target) == 1
    result = json.loads(target.read_text())
    assert result["unreadable_sectors"] == 1
    assert result["not_compared"] == audio.FRAME
    assert sum(song["samples_different"] for song in result["songs"]) == 0
    said = capsys.readouterr().out
    assert "Sectors that could not be read: 1." in said
    assert "are equal" not in said


def test_a_disc_with_too_much_damage_stops(folder, burn, monkeypatch, capsys):
    burn(folder).bad.update(range(100))
    monkeypatch.setattr(exact, "TOO_MANY", 5)
    assert script(folder) == 2
    assert "Too much of this disc cannot be read." in capsys.readouterr().out


def test_a_disc_taken_out_stops(folder, burn, monkeypatch, capsys):
    drive = burn(folder)

    def gone(device, code, *more, **options):
        if code == hardware.RAW_READ:
            raise OSError(0, "", None, 21)
        return drive.ask(device, code, *more, **options)

    monkeypatch.setattr(hardware, "_ask", gone)
    assert script(folder) == 2
    assert "gone" in capsys.readouterr().out


def test_the_claim_changes_with_the_files(tmp_path, burn, capsys):
    folder = tmp_path / "mixed"
    folder.mkdir()
    write(folder / "1.wav", noise(4.5, 1))
    write(folder / "x.wav", noise(4.5, 2, 96000), rate=96000)
    ffmpeg("-i", folder / "x.wav", "-c:a", "flac", folder / "2.flac")
    (folder / "x.wav").unlink()
    write(folder / "x.wav", noise(4.5, 3))
    ffmpeg("-i", folder / "x.wav", "-b:a", "192k", folder / "3.mp3")
    (folder / "x.wav").unlink()
    burn(folder)
    target = tmp_path / "result.json"
    assert script(folder, "--json", target) == 0
    said = capsys.readouterr().out
    assert "Copied: 1." in said
    assert "Converted: 2." in said
    assert "Decoded: 3." in said
    result = json.loads(target.read_text())
    assert [song["compared_with"] for song in result["songs"]] == [
        "file",
        "prepared master",
        "prepared master",
    ]
    assert result["window"]["song"] == 1
    assert result["window"]["compared_with"] == "file"


def test_other_songs_are_refused_before_reading(folder, burn, capsys):
    drive = burn(folder)
    write(folder / "3 More.wav", noise(4.5, 3))
    assert script(folder) == 2
    assert "use --songs" in capsys.readouterr().out
    assert hardware.RAW_READ not in drive.codes
    assert script(folder, "--songs", "1,2") == 0
    assert script(folder, "--songs", "2,1") == 2
    assert script(folder, "--songs", "1,7") == 2


def test_the_same_lengths_with_other_music_are_not_equal(folder, burn, capsys):
    burn(folder)
    write(folder / "1 Hidden Name.wav", noise(5.003, 8))
    write(folder / "2 Other Name.wav", noise(4.501, 9))
    assert script(folder) == 2
    assert "the music is not the same" in capsys.readouterr().out


def test_nothing_is_asked_while_a_disc_burns(folder, burn, monkeypatch, capsys):
    drive = burn(folder)
    monkeypatch.setattr(plugged, "cdrdao_at_work", lambda: True)
    assert script(folder) == 2
    assert not drive.codes


def test_an_empty_drive_is_told(folder, burn, monkeypatch, capsys):
    burn(folder)

    def empty(*more, **options):
        raise OSError(0, "", None, 21)

    monkeypatch.setattr(hardware, "_ask", empty)
    assert script(folder) == 2
    assert "There is no finished music CD" in capsys.readouterr().out


def test_a_folder_without_music_is_told(tmp_path, capsys):
    assert script(tmp_path) == 2
    assert script(tmp_path / "nowhere") == 2
    said = capsys.readouterr().out.splitlines()
    assert said[0].strip() == "The folder cannot be used: empty"
    assert len(said) == 2


def test_the_temporary_copies_are_deleted(folder, burn, tmp_path, monkeypatch):
    burn(folder)
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(temporary))
    assert script(folder) == 0
    assert not list(temporary.iterdir())


def test_the_script_explains_itself():
    said = subprocess.run([sys.executable, SCRIPT, "--help"], capture_output=True, text=True)
    assert said.returncode == 0 and "--json" in said.stdout
