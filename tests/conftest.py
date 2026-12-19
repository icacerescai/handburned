import os
import subprocess
import time
import wave
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never a window on the screen

import pykakasi  # noqa: E402, F401  read here, because `no_drive` changes what it is built on
import pytest  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cdapp import hardware, theme  # noqa: E402
from cdapp.burning import Stage  # noqa: E402
from cdapp.simulator import TICK, SimulatedBurner  # noqa: E402
from cdapp.window import Step, Window  # noqa: E402
from cdapp.words import Words  # noqa: E402


@pytest.fixture(scope="session")
def app():
    made = QApplication.instance() or QApplication([])
    theme.load_font()
    return made


@pytest.fixture(scope="session")
def music(tmp_path_factory):
    folder = tmp_path_factory.mktemp("music")
    for number, seconds in ((1, 5), (2, 4.5)):
        with wave.open(str(folder / f"{number} Song.wav"), "wb") as out:
            out.setparams((2, 2, 44100, 0, "NONE", ""))
            out.writeframes(bytes(range(1, 101)) * int(44100 * 4 * seconds / 100))
    return folder


@pytest.fixture(autouse=True)
def plain_windows(monkeypatch):
    """The tests do not depend on the settings of this PC."""
    monkeypatch.setattr(theme, "_text_scale", lambda: 1.0)
    monkeypatch.setattr(theme, "_contrast_colors", dict)
    theme.follow_windows()


@pytest.fixture(autouse=True)
def no_drive(monkeypatch, tmp_path):
    """No test may reach the real burner, not even to ask it something, nor the real records."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    start = subprocess.Popen

    def guarded(command, *more, **options):
        words = [str(word) for word in command]
        real = Path(words[0]).stem.lower() == "cdrdao"
        assert not real or words[1] in ("show-toc", "read-test"), f"a test ran {words}"
        return start(command, *more, **options)

    def refused(*_more, **_options):
        raise AssertionError("a test asked the real drive")

    monkeypatch.setattr(subprocess, "Popen", guarded)
    monkeypatch.setattr(hardware, "_ask", refused)


@pytest.fixture
def window(app):
    made = Window(SimulatedBurner(), Words("en"))
    made.burner.faster = 24
    made.show()
    made.activateWindow()
    assert QTest.qWaitForWindowActive(made)
    yield made
    made.burner.stop()
    made.step = Step.CHOOSE  # a window that is burning refuses to close
    made.close()


@pytest.fixture
def run():
    """Run the simulated burn by hand until a moment, and collect what was on screen."""

    def until(window, reached) -> list[tuple[Stage, float, str]]:
        window.burner._timer.stop()
        seen = []
        for _ in range(20_000):
            if reached(window):
                return seen
            window.burner.advance()
            window._beat.stop()
            if window.progress and window.progress.stage is Stage.BURNING:
                window.pace.tick(TICK / 1000 * window.burner.faster)
                window._fill(window.pace.shown)
            seen.append((window.progress.stage, window.burnt, window.headline.text()))
        raise AssertionError("the burn never got there")

    return until


@pytest.fixture
def read(app):
    """Let the folder be read. QTest.qWait would hold Python's lock and starve the reader."""

    def wait(window) -> None:
        limit = time.monotonic() + 10
        while window.reading and time.monotonic() < limit:
            app.processEvents()
            time.sleep(0.01)
        assert not window.reading

    return wait
