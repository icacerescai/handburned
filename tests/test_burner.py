"""The window with the real engine behind it, and a fake cdrdao behind the engine."""

import time
from pathlib import Path

import pytest
from test_engine import NO_PROTECTION, SCAN, Bench
from test_folder import needs_tools

import cdapp.details
from cdapp.burner import RealBurner
from cdapp.burning import Stage
from cdapp.engine import Job
from cdapp.folder import read_folder
from cdapp.watch import Kind, Seen
from cdapp.window import Step, Window
from cdapp.words import Words

pytestmark = needs_tools


@pytest.fixture
def window(app, tmp_path, music):
    disc = read_folder(music)
    bench = Bench(tmp_path, disc)

    def make_job(disc, tell, choices):
        return Job(disc, tell, choices, bench.job.tools, bench.windows, 0.01, records=bench.records)

    made = Window(RealBurner(make_job=make_job), Words("en"))
    made.bench = bench
    made.show()
    made.use_disc(disc)
    yield made
    (tmp_path / "hold").unlink(missing_ok=True)
    made.burner.stop()
    made.burner.wait(10)
    made.step = Step.CHOOSE  # a window that is burning refuses to close
    made.close()


def burn(window):
    window.bench.save_script()
    window.start_burning()


def until(app, window, *stages):
    limit = time.monotonic() + 20
    while time.monotonic() < limit:
        app.processEvents()
        if window.progress and window.progress.stage in stages:
            return
        time.sleep(0.005)
    raise AssertionError(f"still at {window.progress}")


OVER = (Stage.READY, Stage.FAILED)


def test_the_window_burns_through_the_engine(app, window):
    burn(window)
    until(app, window, *OVER)
    assert window.headline.text() == "Your CD is ready"
    assert "write" in window.bench.verbs
    assert "Automatic, 16x" in window.details.speed.itemText(0)
    assert "cdrdao write" in window.details.log.toPlainText()
    assert window.strip is None


def test_a_speed_and_a_rehearsal_chosen_in_the_details_reach_the_burner(app, window):
    window.bench.script["disk-info"].insert(0, window.bench.script["disk-info"][0])
    window.details.rehearse.setChecked(True)
    burn(window)
    until(app, window, Stage.PREPARING)
    window.details.speed.setCurrentIndex(window.details.speed.findData(10))
    window.details.speed.activated.emit(window.details.speed.currentIndex())
    until(app, window, *OVER)
    laser = [call for call in window.bench.calls if call[0] in ("simulate", "write")]
    assert [call[0] for call in laser] == ["simulate", "write"]
    assert all(call[call.index("--speed") + 1] == "10" for call in laser)


def test_two_burners_are_shown_as_buttons(app, window):
    second = SCAN.replace("E:\\", "F:\\").replace("ASUS", "LG")
    window.bench.script["scanbus"] = [[0, SCAN + second]]
    burn(window)
    until(app, window, Stage.CHOOSING)
    buttons = [window.picks.itemAt(i).widget() for i in range(window.picks.count())]
    assert [button.text() for button in buttons] == [
        "ASUS SDRW-08U7M-U (E:)",
        "LG SDRW-08U7M-U (F:)",
    ]
    buttons[1].click()
    until(app, window, *OVER)
    write = next(call for call in window.bench.calls if call[0] == "write")
    assert write[write.index("--device") + 1] == "F:"
    assert window.picks.count() == 0


def test_no_protection_is_said_before_burning(app, window):
    window.bench.script["drive-info"] = [[0, NO_PROTECTION]]
    burn(window)
    until(app, window, Stage.ASKING)
    assert window.headline.text() == "This burner has no protection against interruptions"
    assert window.main.text() == "Burn anyway"
    assert "write" not in window.bench.verbs
    window.main.click()
    until(app, window, *OVER)
    assert window.progress.stage is Stage.READY


def test_cancelling_a_question_ends_the_job(app, window):
    window.bench.script["drive-info"] = [[0, NO_PROTECTION]]
    burn(window)
    until(app, window, Stage.ASKING)
    window.side.click()
    window.burner.wait(10)
    app.processEvents()
    assert window.step is Step.DISC
    assert window.progress is None
    assert "write" not in window.bench.verbs


def test_a_cancelled_job_and_the_next_one_do_not_mix(app, window):
    window.bench.windows.discs = [False]
    burn(window)
    until(app, window, Stage.WAITING)
    window.side.click()
    window.bench.windows.discs = [True]
    window.start_burning()
    until(app, window, *OVER)
    assert window.progress.stage is Stage.READY


def test_the_window_cannot_be_closed_or_cancelled_once_the_laser_starts(app, window):
    hold = window.bench.folder / "hold"
    hold.touch()
    burn(window)
    until(app, window, Stage.BURNING)
    assert not window.side.isVisible()
    assert not window.burner.stop()
    assert not window.close()
    assert "would ruin it" in window.more.text()
    hold.unlink()
    until(app, window, *OVER)
    assert window.progress.stage is Stage.READY


def test_closing_while_preparing_stops_the_job_and_tidies_up(app, window):
    burn(window)
    until(app, window, Stage.WAITING)
    job = window.burner._job
    assert window.close()
    assert not job.runner.work.exists()
    assert "write" not in window.bench.verbs


def test_the_record_opens_from_the_details(app, window, monkeypatch):
    opened = []
    monkeypatch.setattr(cdapp.details.QDesktopServices, "openUrl", opened.append)
    burn(window)
    until(app, window, *OVER)
    window._toggle_details()
    button = window.details.open_record
    assert button.isVisible() and button.text() == "Open the record"
    button.click()
    record = Path(opened[0].toLocalFile())
    assert record.parent == window.bench.records
    assert "Writing finished successfully." in record.read_text(encoding="utf-8")


class FakeWatch:
    made = []

    def __init__(self, tell):
        self.tell, self.going = tell, False
        FakeWatch.made.append(self)

    def start(self):
        self.going = True
        self.tell(Seen(Kind.READY, "ASUS"))

    def stop(self):
        self.going = False

    def join(self, _seconds=None):
        assert not self.going


def test_the_watch_lets_go_of_the_burner_during_a_burn(app, window):
    FakeWatch.made = []
    window.burner._make_watch = FakeWatch
    window.burner.watch()
    app.processEvents()
    assert window.place.text() == "ASUS ready. Put in a blank CD"
    (first,) = FakeWatch.made
    burn(window)
    assert not first.going
    first.tell(Seen(Kind.USED, "ASUS"))  # too late to count
    until(app, window, Stage.CHECKING, *OVER)
    assert len(FakeWatch.made) == 1
    until(app, window, *OVER)
    assert not window.place.isVisible()
    limit = time.monotonic() + 5
    while len(FakeWatch.made) == 1 and time.monotonic() < limit:
        app.processEvents()
    assert [each.going for each in FakeWatch.made] == [False, True]
    window.side.click()
    app.processEvents()
    assert window.step is Step.CHOOSE
    assert window.place.text() == "ASUS ready. Put in a blank CD"
    window.burner.wait(5)
    assert not FakeWatch.made[-1].going
    assert len(FakeWatch.made) == 2
