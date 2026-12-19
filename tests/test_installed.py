"""How the program behaves once it is installed. installer/check.py tries the real package."""

import ctypes
import json
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QImage
from test_folder import needs_tools

from cdapp import __main__, programs, start
from cdapp.check import check


@pytest.fixture
def installed(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Handburned.exe"))
    return tmp_path


def test_the_installed_program_only_uses_its_own_tools(installed, monkeypatch):
    elsewhere = installed / "elsewhere"
    for folder in (elsewhere, own := installed / "tools" / "ffmpeg"):
        folder.mkdir(parents=True)
        (folder / "ffprobe.exe").touch()
    (elsewhere / "ffmpeg.exe").touch()
    monkeypatch.setenv("PATH", str(elsewhere))
    monkeypatch.setenv("CDAPP_TOOLS", str(elsewhere))
    assert programs.find("ffprobe") == str(own / "ffprobe.exe")
    assert programs.find("ffmpeg") is None


@pytest.mark.parametrize(
    ("language", "words"), [(0x0C0A, "no pudo abrirse"), (0x0409, "could not open")]
)
def test_a_failure_at_the_start_is_told_in_plain_words(monkeypatch, tmp_path, language, words):
    def broken():
        raise ModuleNotFoundError("No module named '_socket'")

    shown = []
    monkeypatch.setattr(__main__, "main", broken)
    monkeypatch.setattr(sys, "argv", ["Handburned.exe"])
    monkeypatch.setattr(ctypes.windll.user32, "MessageBoxW", lambda *said: shown.append(said[1]))
    monkeypatch.setattr(
        ctypes.windll.kernel32, "GetUserDefaultUILanguage", lambda: language, raising=False
    )
    assert start.start() == 1
    file = tmp_path / "local" / "Handburned" / "records" / "could-not-open.txt"
    assert words in shown[0] and str(file) in shown[0]
    assert "Traceback" not in shown[0] and "_socket" not in shown[0]
    assert "_socket" in file.read_text("utf-8")


def test_a_check_never_opens_a_message(monkeypatch, tmp_path):
    monkeypatch.setattr(__main__, "main", lambda: 1 / 0)
    monkeypatch.setattr(sys, "argv", ["Handburned.exe", "--check", "music", "result"])
    monkeypatch.setattr(ctypes.windll.user32, "MessageBoxW", lambda *_: pytest.fail("a window"))
    assert start.start() == 1


def test_a_check_of_a_folder_without_music_says_so(tmp_path):
    (tmp_path / "empty").mkdir()
    assert check(tmp_path / "empty", tmp_path / "result") == 1
    report = json.loads((tmp_path / "result" / "report.json").read_text("utf-8"))
    assert report["problem"] == "empty"


@needs_tools
def test_a_check_prepares_the_music_and_never_asks_to_write(tmp_path, music, monkeypatch):
    """conftest.py fails if cdrdao is asked for more than reading the music."""
    asked = []

    def run(self, command, **_options):
        asked.append(command[1])
        if command[1] == "scanbus":
            raise programs.ProgramFailed("no burner")
        return real(self, command, **_options) if "ffmpeg" in command[0] else ""

    real = programs.Runner.run
    monkeypatch.setattr(programs.Runner, "run", run)
    monkeypatch.setattr("cdapp.engine.find", lambda name: programs.find(name) or name)
    assert check(music, tmp_path / "result") == 0
    report = json.loads((tmp_path / "result" / "report.json").read_text("utf-8"))
    assert report["drive_problem"] == "no_burner"
    assert len(report["master"]["starts"]) == 2
    assert (tmp_path / "result" / "master.wav").stat().st_size > 9 * 44100 * 4
    assert {"write", "simulate", "unlock", "blank"}.isdisjoint(asked)
    assert "read-test" in asked


@needs_tools
def test_a_check_without_a_burner_asks_no_drive(tmp_path, music, monkeypatch):
    asked = []

    def run(self, command, **_options):
        asked.append(command[1])
        return real(self, command, **_options) if "ffmpeg" in command[0] else ""

    real = programs.Runner.run
    monkeypatch.setattr(programs.Runner, "run", run)
    monkeypatch.setattr("cdapp.engine.find", lambda name: programs.find(name) or name)
    assert check(music, tmp_path / "result", burner=False) == 0
    assert {"scanbus", "drive-info", "disk-info", "read-toc"}.isdisjoint(asked)
    assert "read-test" in asked


def test_the_symbol_of_setup_has_no_box_and_air_around_it(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "installer"))
    import build

    monkeypatch.setattr(build, "WORK", tmp_path)
    pictures = sorted(build.symbols().glob("*.png"))
    assert len(pictures) == 2 * len(build.SIDES)
    for picture in pictures:
        image = QImage(str(picture))
        side = image.width()
        assert (side, side) == (image.height(), int(picture.stem.split("-")[1]))
        painted = [
            (x, y) for x in range(side) for y in range(side) if image.pixelColor(x, y).alpha()
        ]
        for low, high in ((min(where), max(where)) for where in zip(*painted, strict=True)):
            assert low >= side * 0.15 and high < side * 0.85
        left, top = (min(where) for where in zip(*painted, strict=True))
        assert (left, top) not in painted  # the corner of a circle is empty, and that of a box not
