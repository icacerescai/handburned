"""What stays in the record of a burn, and what must not be in it."""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_engine import BROKEN, Bench
from test_folder import needs_tools

from cdapp.brand import NAME
from cdapp.burning import Problem, Stage
from cdapp.folder import read_folder
from cdapp.record import KEPT, NAMES, Record, usual_folder

pytestmark = needs_tools


@pytest.fixture
def bench(tmp_path, music):
    return Bench(tmp_path, read_folder(music))


def kept(bench):
    (path,) = bench.records.glob("*.txt")
    return path.read_bytes().decode()


def test_the_record_holds_the_details_and_all_that_cdrdao_said(bench):
    bench.run()
    text = kept(bench)
    for line in bench.lines:
        assert line in text
    assert "Wrote 459 of 459 MB (Buffers 100%  99%)." in text
    assert text.count("Writing finished successfully.") == 1
    assert re.search(r"write took \d+ s; sent 0% at \d+ s", text)
    stages = re.findall(r"^\S+  \[(\w+)\]$", text, re.M)
    assert stages == [each.value for each in bench.stages]


def test_the_record_says_how_a_burn_failed(bench):
    bench.script["write"] = [[1, BROKEN]]
    bench.run()
    assert bench.end.problem is Problem.WRITE  # read from the same file, after older lines
    assert "ERROR: Write data failed." in kept(bench)
    assert kept(bench).rstrip().endswith("failed: write")


def test_the_record_has_no_folders_and_no_names_of_songs(bench, tmp_path):
    bench.job.disc.tracks[0].title = "A secret song"
    bench.run()
    for private in ("secret", str(Path.home()), str(bench.job.disc.tracks[0].path.parent)):
        assert private not in kept(bench)


def test_a_damaged_song_is_told_without_its_folder(bench, tmp_path):
    bench.job.disc.tracks[0].path = tmp_path / "gone.wav"
    bench.run()
    assert "gone.wav" in kept(bench)
    assert str(tmp_path) not in kept(bench)
    assert not any(str(tmp_path) in line for line in bench.lines)


def test_a_cancelled_job_says_so(bench):
    bench.react = lambda progress: progress.stage is Stage.WAITING and bench.job.cancel()
    bench.run()
    assert kept(bench).rstrip().endswith("cancelled before writing")


def test_the_record_goes_on_when_the_program_is_killed_in_the_middle(tmp_path, music):
    """cdrdao finishes the disc by itself, and what it says is not lost."""
    hold = tmp_path / "hold"
    hold.touch()
    paths = os.pathsep.join(sys.path)
    script = Path(__file__).parent / "burn_once.py"
    command = [sys._base_executable, str(script), str(tmp_path), str(music)]
    program = subprocess.Popen(command, env={**os.environ, "PYTHONPATH": paths})
    limit = time.monotonic() + 30

    def wait_for(text):
        while True:
            said = "".join(p.read_bytes().decode() for p in tmp_path.glob("records/*"))
            if text in said:
                return said
            assert time.monotonic() < limit, "the record never got there"
            time.sleep(0.02)

    try:
        assert "Writing finished" not in wait_for("Writing track 05")
        program.kill()
        program.wait()
    finally:
        program.kill()
        hold.unlink()
    wait_for("Writing finished successfully.")


def test_a_record_held_by_another_program_does_not_stop_the_burn(bench):
    """`Path.open` refuses it, as Windows does with a locked file."""
    path = bench.job.record.path
    path.unlink()
    path.mkdir()
    assert bench.run().end.stage is Stage.READY


def test_without_a_place_for_records_it_still_burns(tmp_path, music):
    (tmp_path / "records").write_text("in the way")
    assert Bench(tmp_path, read_folder(music)).run().end.stage is Stage.READY


def test_only_the_last_ten_are_kept(tmp_path):
    (tmp_path / "mine.txt").touch()
    made = []
    for _ in range(KEPT + 3):
        record = Record(tmp_path)
        record.keep_names([("D", "A")])
        made.append(record.path)
    left = {path for path in tmp_path.iterdir() if path.name != "mine.txt"}
    assert left == {each for path in made[-KEPT:] for each in (path, path.with_suffix(NAMES))}
    assert (tmp_path / "mine.txt").exists()


def test_records_live_in_the_local_folder_of_the_app(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "L:/here")
    assert usual_folder() == Path("L:/here", NAME, "records")
