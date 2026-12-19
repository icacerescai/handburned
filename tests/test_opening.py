"""The logo that the laser writes while the program loads."""

import ctypes
import re
import sys
import threading
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import cdapp.opening
from cdapp import __main__, brand, drawing, start, theme
from cdapp.opening import COLD, ON_DARK, ON_LIGHT, PACE, WRITING, Home, place_of_disc
from cdapp.songs import Button
from cdapp.window import Step

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(app, monkeypatch):
    """Opens the program with the simulated burner. `wait` holds the loading until it is set."""
    made = []
    monkeypatch.setattr(cdapp.opening, "motion_allowed", lambda: True)

    def begin(wait: threading.Event | None = None, load=__main__.load) -> Home:
        def slowly():
            if wait:
                assert wait.wait(20)
            return load(True)

        home = Home(slowly, cdapp.opening.STRIP)
        made.append(home)
        home.begin()
        return home

    yield begin
    for home in made:
        if home.inside:
            home.inside.step = Step.CHOOSE
        home.close()


def until(reached) -> bool:
    """Like QTest.qWait, but without holding Python's lock, which the loading needs."""
    limit = time.monotonic() + 10
    while not reached() and time.monotonic() < limit:
        QApplication.processEvents()
        time.sleep(0.002)
    return reached()


def opened(home: Home) -> bool:
    return home.opening.isHidden() and home.inside is not None


def color_at(home: Home, x: float, y: float) -> str:
    """The colour at a point of the logo, in its own box of 256."""
    drawn = cdapp.opening.logo(QColor(theme.look().paper).lightnessF() < 0.5)
    point = home.opening._place(drawn).map(QPoint(round(x), round(y)))
    return home.opening.grab().toImage().pixelColor(point).name().upper()


def test_the_laser_draws_the_logo_and_the_window_takes_its_place(home):
    hold = threading.Event()
    home = home(hold)
    opening = home.opening
    assert home.isVisible() and opening.isVisible()
    assert until(lambda: opening.seconds > WRITING * 0.6)
    disc_begins, stem = (231, 124), (93, 120)
    assert color_at(home, *stem) == ON_LIGHT  # the h is there, and the disc is not closed
    assert color_at(home, 24, 128) != ON_LIGHT
    assert until(lambda: opening.drawn)
    assert color_at(home, *disc_begins) == color_at(home, 24, 128) == ON_LIGHT
    hold.set()
    assert until(lambda: opened(home))
    assert [w for w in QApplication.topLevelWidgets() if w.isVisible()] == [home]
    assert QApplication.focusWidget() is home.inside.main


def test_there_is_no_jump_when_the_drawing_leaves(home, monkeypatch):
    end, last = cdapp.opening.Opening._end, []

    def seen(opening):
        opening.left = 1.0  # its last picture
        last.append(opening.parentWidget().grab().toImage())
        end(opening)

    monkeypatch.setattr(cdapp.opening.Opening, "_end", seen)
    monkeypatch.setattr(Button, "by_keyboard", False)  # as when the program starts
    home = home()
    assert until(lambda: opened(home))
    assert home.grab().toImage() == last[0]
    assert not home.inside.language.property("ring")  # nor had the keyboard for a moment


@pytest.mark.parametrize("strip", [True, False])
@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_the_logo_lies_where_the_disc_will_be(home, monkeypatch, scale, strip):
    monkeypatch.setattr(theme, "_text_scale", lambda: scale)
    theme.follow_windows()
    home = home()
    home.opening.foot = theme.scaled(cdapp.opening.STRIP) if strip else 0
    home.opening.skip()
    assert until(lambda: opened(home))
    if not strip:  # as with the real burner
        home.inside.strip.hide()
        home.inside.strip = None
    home.resize(1040 * scale, 720 * scale)
    QApplication.processEvents()
    home.inside.view.settle()
    expected = place_of_disc(home.width(), home.height() - home.opening.foot)
    assert home.inside.view.place == pytest.approx(expected, abs=1)


@pytest.mark.parametrize(
    "skip",
    [
        lambda opening: QTest.keyClick(opening, Qt.Key.Key_Space),
        lambda opening: QTest.mouseClick(opening, Qt.MouseButton.LeftButton),
    ],
)
def test_a_key_or_a_click_goes_straight_to_the_window(home, skip):
    home = home()
    skip(home.opening)
    assert home.opening.drawn  # if it still loads, the logo is whole
    assert until(lambda: home.inside is not None)
    QApplication.processEvents()
    QApplication.processEvents()
    assert opened(home)
    assert home.inside.step is Step.CHOOSE and not home.inside.reading


def test_a_slow_start_keeps_the_logo_still(home):
    hold = threading.Event()
    home = home(hold)
    home.opening.seconds = WRITING
    assert until(lambda: not home.opening._beat.isActive())
    before = home.grab().toImage()
    QTest.qWait(150)
    assert home.opening.isVisible() and home.grab().toImage() == before
    hold.set()
    assert until(lambda: opened(home))


def test_without_animations_the_logo_is_whole_from_the_first_moment(home, monkeypatch):
    monkeypatch.setattr(cdapp.opening, "motion_allowed", lambda: False)
    hold = threading.Event()
    home = home(hold)
    assert home.opening.drawn and not home.opening._beat.isActive()
    assert color_at(home, 24, 128) == ON_LIGHT
    hold.set()
    seen = []
    home.opening.over.connect(lambda: seen.append(home.opening.left))
    assert until(lambda: opened(home))
    assert seen == [0.0]


def test_on_dark_paper_the_logo_has_its_light_colors(home, monkeypatch):
    monkeypatch.setattr(theme, "_contrast_colors", lambda: {"paper": "#000000"})
    theme.follow_windows()
    home = home(threading.Event())
    home.opening.skip()
    assert color_at(home, 24, 128) == ON_DARK
    assert color_at(home, 93, 120) == ON_DARK


@pytest.mark.parametrize("where", ["reading", "building"])
def test_a_failure_takes_the_logo_away_and_is_told(app, monkeypatch, where):
    def broken(*_):
        raise ModuleNotFoundError("No module named '_socket'")

    shown, homes = [], []
    monkeypatch.setattr(__main__, "QApplication", lambda *_: app)
    monkeypatch.setattr(app, "exec", QApplication.exec, raising=False)
    monkeypatch.setattr(__main__, "load", broken if where == "reading" else lambda _: broken)
    real = Home.begin
    monkeypatch.setattr(Home, "begin", lambda home: (homes.append(home), real(home)))
    monkeypatch.setattr(sys, "argv", ["Handburned.exe"])
    monkeypatch.setattr(ctypes.windll.user32, "MessageBoxW", lambda *said: shown.append(said[1]))
    assert start.start() == 1
    assert len(shown) == 1 and "Handburned" in shown[0]
    assert not homes[0].isVisible()


def test_closing_while_it_loads_never_starts_the_burner(home):
    hold, built = threading.Event(), []
    home = home(hold, load=lambda _: lambda *_: built.append(True))
    home.close()
    hold.set()
    QTest.qWait(100)
    assert not home.isVisible() and not built


def test_a_disc_being_burned_keeps_the_window_open(home, run):
    home = home()
    home.opening.skip()
    assert until(lambda: opened(home))
    window = home.inside
    window.strip.fits.click()
    window.start_burning()
    run(window, lambda window: window.busy and not window.progress.stage.can_stop)
    assert not home.close() and home.isVisible()


def test_the_drawing_is_the_one_of_the_brand():
    """scripts/drawing.py makes it. If the drawing in brand/ changes, run it again."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import drawing as maker
    finally:
        sys.path.pop(0)
    made = (ROOT / "src" / "cdapp" / "drawing.py").read_text("utf-8")
    assert made == maker.read(maker.DRAWING.read_text("utf-8"))
    logo = (ROOT / "brand" / "logo" / "svg" / "simbolo-claro.svg").read_text("utf-8")
    assert {drawing.DISC, drawing.H} == set(re.findall(r' d="([^"]+)"', logo))


@pytest.mark.parametrize("dark", [False, True])
def test_all_of_it_cools_to_one_blue(app, dark):
    """Orange is only for the laser and what it has just written."""
    logo = cdapp.opening.Logo(dark)

    def warm(seconds: float, inside) -> int:
        picture, kept = (QImage(256, 256, QImage.Format.Format_ARGB32) for _ in range(2))
        kept.fill(0)
        painter = QPainter(kept)
        logo.paint_cooled(painter, 0.0, seconds * PACE)
        painter.end()
        picture.fill(0)
        painter = QPainter(picture)
        painter.drawImage(0, 0, kept)
        logo.paint_trail(painter, seconds * PACE)
        painter.end()
        points = (picture.pixelColor(x, y) for x in range(256) for y in range(256) if inside(x, y))
        return sum(point.alpha() > 40 and point.red() > point.blue() for point in points)

    assert warm(WRITING * 0.4, lambda x, y: True) > 1000
    assert warm(WRITING, lambda x, y: True) == 0
    # The laser passes close to the h when it closes the disc, and leaves nothing there.
    after = WRITING - COLD + 0.15
    assert warm(after, lambda x, y: logo.h.contains(QPointF(x, y))) == 0
    assert warm(after, lambda x, y: True) > 0

    picture = QImage(256, 256, QImage.Format.Format_RGB32)
    picture.fill(Qt.GlobalColor.white)
    painter = QPainter(picture)
    logo.paint_whole(painter)
    painter.end()
    colors = {picture.pixelColor(x, y).name() for x in range(256) for y in range(256)}
    assert colors == {"#ffffff", (ON_DARK if dark else ON_LIGHT).lower()}


def test_the_icon_is_the_one_of_the_brand():
    """Windows shows it in the window, in the taskbar and on the installed program."""
    used = ROOT / "src" / "cdapp" / "assets" / brand.ICON
    assert used.read_bytes() == (ROOT / "brand" / "logo" / brand.ICON).read_bytes()
