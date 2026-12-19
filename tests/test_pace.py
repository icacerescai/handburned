import pytest

from cdapp.pace import Pace

MUSIC = 3000.0


def follow(real_speed: float) -> list[float]:
    """The picture during a burn that really goes at this speed."""
    pace, shown = Pace(MUSIC), []
    for second in range(round(MUSIC / real_speed)):
        pace.report(second * real_speed / MUSIC)
        pace.tick(1)
        shown.append(pace.shown)
    return shown


@pytest.mark.parametrize("speed", [4, 8, 12, 16, 24])
def test_it_only_moves_forward_and_never_jumps(speed):
    shown = follow(speed)
    steps = [b - a for a, b in zip([0.0, *shown], shown, strict=False)]
    assert min(steps) >= 0
    assert max(steps) <= 2 / Pace(MUSIC).total + 1e-9


@pytest.mark.parametrize("speed", [4, 8, 12, 16, 24])
def test_it_is_never_complete_by_itself(speed):
    pace = Pace(MUSIC)
    pace.report(1.0)
    for _ in range(10_000):
        pace.tick(1)
    assert 0.9 < pace.shown < 1


def test_reports_correct_a_slow_burner():
    halfway = round(MUSIC / 6 / 2)
    assert follow(6)[halfway] == pytest.approx(0.5, abs=0.12)


def test_it_slows_down_before_the_end():
    pace = Pace(MUSIC)
    speeds = {}
    while pace.shown < 0.98:
        pace.report(pace.shown)
        before = pace.shown
        pace.tick(1)
        speeds[round(before, 2)] = pace.shown - before
    assert speeds[0.97] < speeds[0.5] / 2


def test_it_expects_what_real_burns_took():
    """Megabytes of music and seconds, from three real burns at 24x."""
    for size, took in ((459, 229), (459, 231), (538, 254)):
        assert Pace(size * 2**20 / 176400, 24).total == pytest.approx(took, rel=0.02)
