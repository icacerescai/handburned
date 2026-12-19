"""What the disc shows, measured on its picture."""

from itertools import accumulate
from math import cos, radians, sin

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QWidget

from cdapp import theme
from cdapp.disc import EDGE, radius_at
from cdapp.disc_view import DiscView
from cdapp.samples import sample

# 99 songs, and 56 of them, near the edge, last a few seconds.
CROWDED = [95] * 37 + [5] * 56 + [60] * 6
SIZES = [100, 260, 350, 560]  # of the disc; 350 is what the smallest window gives
DARK = theme.Look(paper="#202020", ink="#FFFFFF", contrast=True)


@pytest.fixture
def draw(app):
    """The disc with some songs, and the part of them that the laser has passed."""

    def picture(songs, part, size=560, ratio=1.0, checked=False, heat=1.0):
        view, side = DiscView(None), size + 40
        view.resize(side, side)
        view.put((side / 2, side / 2, size), animate=False)
        view.bounds, view.checked = [0, *accumulate(songs)], checked
        view.burnt, view.heat = part * view.bounds[-1], heat if 0 < part < 1 else 0.0
        made = QImage(round(side * ratio), round(side * ratio), QImage.Format.Format_RGB32)
        made.setDevicePixelRatio(ratio)
        made.fill(theme.look().paper)
        view.render(made, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        made.setDevicePixelRatio(1)
        return made

    return picture


def tone(picture, size, songs, first, last):
    """The mean light, from 0 to 255, between the beginnings of two songs."""
    bounds, middle = [0, *accumulate(songs)], picture.width() / 2
    scale = size / 2 / EDGE * middle / (size / 2 + 20)
    start, end = (radius_at(bounds[song]) * scale for song in (first, last))
    steps = max(4, round((end - start) * 2))
    found = [
        picture.pixelColor(
            int(middle + (start + (end - start) * (step + 0.5) / steps) * cos(radians(angle))),
            int(middle + (start + (end - start) * (step + 0.5) / steps) * sin(radians(angle))),
        ).lightnessF()
        for step in range(steps)
        for angle in range(0, 360, 5)
    ]
    return 255 * sum(found) / len(found)


@pytest.mark.parametrize("look", [theme.Look(), DARK], ids=["light", "dark"])
@pytest.mark.parametrize("ratio", [1.0, 1.5])
@pytest.mark.parametrize("size", SIZES)
def test_very_short_songs_do_not_look_burned(draw, monkeypatch, size, ratio, look):
    monkeypatch.setattr(theme, "_look", look)
    for part in (0.02, 0.6):  # with the laser far from them, and near
        made = draw(CROWDED, part, size, ratio)
        band = tone(made, size, CROWDED, 38, 92)
        # On the smallest disc they take one pixel, beside the line where the music ends.
        assert band == pytest.approx(
            tone(made, size, CROWDED, 31, 36), abs=12 if size > 100 else 25
        )


@pytest.mark.parametrize("ratio", [1.0, 1.5])
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("checked", [False, True])
def test_once_burned_they_look_as_burned_as_the_rest(draw, size, ratio, checked):
    made = draw(CROWDED, 1, size, ratio, checked)
    band = tone(made, size, CROWDED, 38, 92)
    assert band == pytest.approx(tone(made, size, CROWDED, 31, 36), abs=20)


@pytest.mark.parametrize("heat", [1.0, 0.0])  # with the laser on, and if it stopped there
def test_the_laser_crosses_them_as_any_other_song(draw, heat):
    """Half of them are behind it and half ahead, and only what it passed is burned."""
    bounds = [0, *accumulate(CROWDED)]
    made = draw(CROWDED, bounds[65] / bounds[-1], heat=heat)
    plain = draw([bounds[65], bounds[-1] - bounds[65]], bounds[65] / bounds[-1], heat=heat)
    for first, last in ((38, 60), (70, 92)):
        crowd = tone(made, 560, CROWDED, first, last)
        assert crowd == pytest.approx(tone(plain, 560, CROWDED, first, last), abs=15)


@pytest.mark.parametrize("size", [350, 560])
def test_a_normal_album_keeps_all_its_lines(draw, monkeypatch, size):
    songs = [track.seconds for track in sample().tracks]
    made = [draw(songs, part, size) for part in (0, 0.5, 1)]
    monkeypatch.setattr("cdapp.disc_view.ROOM", 0.001)  # every line whole, whatever is beside it
    assert made == [draw(songs, part, size) for part in (0, 0.5, 1)]
