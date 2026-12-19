from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QAccessible, QDropEvent, QIcon, QMouseEvent, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

import cdapp.disc_view
import cdapp.window
from cdapp import cdtext, theme
from cdapp.brand import ICON
from cdapp.burner import RealBurner
from cdapp.burning import Problem, Progress, Stage
from cdapp.disc import Source
from cdapp.samples import sample
from cdapp.simulator import Scene, in_the_burner
from cdapp.watch import Kind, Seen
from cdapp.window import Step, Window
from cdapp.words import Words


def at(stage):
    return lambda window: window.progress.stage is stage


def press(key):
    target = QApplication.focusWidget()
    assert target, "nothing has the keyboard"
    QTest.keyClick(target, key)


def tab_to(target, limit=80):
    for _ in range(limit):
        if QApplication.focusWidget() is target:
            return
        press(Qt.Key.Key_Tab)
    raise AssertionError("Tab never reaches it")


def by_one_band():
    """The sample is a mix. This is a record, where no song has to show its artist."""
    disc = sample()
    for track in disc.tracks:
        track.artist = disc.artist
    return disc


def test_the_whole_journey_with_the_keyboard(window, run):
    tab_to(window.strip.fits)
    press(Qt.Key.Key_Return)
    assert window.step is Step.DISC
    first, second = window.songs.rows[0].title, window.songs.rows[1].title
    tab_to(first)
    first.selectAll()
    QTest.keyClicks(first, "Blinds")
    press(Qt.Key.Key_Return)
    assert QApplication.focusWidget() is second
    assert window.disc.tracks[0].title == "Blinds"
    tab_to(window.burn)
    press(Qt.Key.Key_Return)
    run(window, at(Stage.READY))
    assert window.headline.text() == "Your CD is ready"
    assert QApplication.focusWidget() is window.main


def test_the_sample_speaks_the_language_of_the_window(window):
    window.strip.fits.click()
    assert (window.disc.title, window.disc.tracks[2].title) == ("Car Mix", "Route 1")
    window.language.click()
    window.strip.long.click()
    assert window.disc.title == "Mix Auto (edición completa)"
    assert window.disc.tracks[-2].title == "Ruta 1 (en vivo)"


def test_a_long_disc_cannot_be_burned_until_it_fits(window):
    window.use_disc(sample(too_long=True))
    assert window.headline.text() == "4 minutes too long"
    assert not window.burn.isEnabled()
    window.start_burning()
    assert window.step is Step.DISC
    window.songs.rows[-1].leave.click()
    assert window.headline.text() == "Fits"
    assert window.burn.isEnabled()
    window.songs.rows[-1].leave.click()
    assert window.headline.text() == "4 minutes too long"


def test_songs_left_out_are_not_burned(window, run):
    window.use_disc(sample())
    window.songs.rows[0].leave.click()
    window.start_burning()
    names = {name for stage, _, name in run(window, at(Stage.READY)) if stage is Stage.BURNING}
    assert names == {track.title for track in window.disc.tracks[1:]}


def test_the_disc_fills_forward_and_completes_only_at_the_end(window, run):
    window.use_disc(sample())
    window.start_burning()
    seen = run(window, at(Stage.READY))
    burning = [burnt for stage, burnt, _ in seen if stage is Stage.BURNING]
    assert burning == sorted(burning)
    assert 0.9 < burning[-1] < 1
    window._finish.setCurrentTime(window._finish.duration())
    assert window.burnt == 1


def test_a_failure_stops_the_picture_at_once(window, run):
    window.use_disc(sample())
    window.burner.outcome = Problem.WRITE
    window.start_burning()
    seen = run(window, at(Stage.FAILED))
    last = [burnt for stage, burnt, _ in seen if stage is Stage.BURNING][-1]
    assert window.headline.text() == "The CD could not be finished"
    QTest.qWait(250)
    assert window.burnt == last


@pytest.mark.parametrize("problem", Problem)
def test_every_problem_offers_a_way_out(window, run, problem):
    window.use_disc(sample())
    window.strip.outcome.setCurrentIndex(window.strip.outcome.findData(problem))
    window.start_burning()
    run(window, at(Stage.FAILED))
    assert window.hint.text()
    assert window.main.isVisible() and window.side.isVisible()
    window.main.click()
    run(window, at(Stage.READY))


def test_checking_is_called_checking(window, run):
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.VERIFYING))
    assert window.headline.text() == "Checking the result"
    assert window.view.label == ""


def test_the_window_stays_open_while_the_laser_is_on(window, run):
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.BURNING))
    assert not window.side.isVisible()
    assert not window.close()
    assert window.isVisible()


def test_cancel_before_the_laser_goes_back_to_the_songs(window, run):
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.PREPARING))
    window.side.click()
    assert window.step is Step.DISC
    assert not window.burner._timer.isActive()


def test_less_movement_shows_the_same_information(window, run, monkeypatch):
    def record():
        window.use_disc(sample())
        window.start_burning()
        return run(window, at(Stage.READY))

    moving = record()
    for module in (cdapp.window, cdapp.disc_view):
        monkeypatch.setattr(module, "motion_allowed", lambda: False)
    window.side.click()
    still = record()
    burning = [each for each in still if each[0] is Stage.BURNING]
    assert burning == [each for each in moving if each[0] is Stage.BURNING]
    assert [name for _, _, name in still] == [name for _, _, name in moving]
    assert window.view.place == window.view._route[1]
    assert window.view._turned == 0


def test_dropping_a_folder_reports_what_is_wrong_with_it(window, read, tmp_path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(tmp_path))])
    copy, left, none = Qt.DropAction.CopyAction, Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0)
    window.dropEvent(QDropEvent(QPointF(400, 200), copy, data, left, none))
    read(window)
    assert window.headline.text() == "There is no music in this folder"
    assert window.main.isVisible()


def test_a_new_choice_beats_a_folder_still_being_read(window):
    window.open_folder(Path("nowhere"))
    window.use_disc(sample())
    QTest.qWait(200)
    assert window.step is Step.DISC


def titles(window):
    shown = [row.title.text() for row in window.songs.rows]
    assert shown == [track.title for track in window.disc.tracks]
    return shown


def test_songs_change_places_with_the_keyboard(window):
    window.use_disc(by_one_band())
    one, two, three, *_ = titles(window)
    field = window.songs.rows[0].title
    field.setFocus()
    alt = Qt.KeyboardModifier.AltModifier
    QTest.keyClick(field, Qt.Key.Key_Up, alt)  # already the first
    assert titles(window)[0] == one
    QTest.keyClick(field, Qt.Key.Key_Down, alt)
    QTest.keyClick(field, Qt.Key.Key_Down, alt)
    assert titles(window)[:3] == [two, three, one]
    assert QApplication.focusWidget() is field
    assert field.accessibleName() == "Name of song 3"
    assert window.songs.rows[2].number.text() == "3"
    assert window.view.highlight == 2
    window.artist.setFocus()
    press(Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is window.songs.rows[0].title
    press(Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is window.songs.rows[0].leave
    press(Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is window.songs.rows[1].title
    window.songs.rows[-1].leave.setFocus()
    press(Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is window.other


def test_songs_change_places_by_dragging_their_number(window):
    window.use_disc(sample())
    QTest.qWait(20)
    one, two, three, *_ = titles(window)
    row = window.songs.rows[0]
    handle, left, none = row.number, Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0)
    QTest.mousePress(handle, left, none, handle.rect().center())
    below = handle.rect().center() + QPoint(0, round(row.height() * 1.9))
    QTest.mouseMove(handle, below)
    where = QPointF(below)
    moved = QMouseEvent(
        QEvent.Type.MouseMove, where, QPointF(handle.mapToGlobal(below)), left, left, none
    )
    QApplication.sendEvent(handle, moved)
    QTest.mouseRelease(handle, left, none, handle.rect().center())
    assert titles(window)[:3] == [two, three, one]
    assert window.disc.bounds()[1] == window.disc.tracks[0].seconds


def test_the_new_place_is_announced(window, monkeypatch):
    window.use_disc(sample())
    said = []
    monkeypatch.setattr(window, "_say", said.append)
    QTest.keyClick(window.songs.rows[0].title, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert said == ["Persianas is now in place 2"]


FLAC, HIGH = Source("flac", 44100, 2, 16), Source("flac", 96000, 2, 24)
MP3, AAC = Source("mp3", 44100, 2, 0), Source("aac", 44100, 2, 0)


@pytest.mark.parametrize(
    ("sources", "line"),
    [
        ([FLAC], "Lossless, copied exactly"),
        ([FLAC, HIGH], "Lossless, converted once to CD quality"),
        ([MP3], "MP3, at the quality of your files"),
        ([MP3, AAC], "AAC and MP3, at the quality of your files"),
        ([FLAC, MP3], "Lossless and MP3, each at the quality of its file"),
    ],
)
def test_one_line_tells_where_the_sound_comes_from(window, sources, line):
    disc = sample()
    for index, track in enumerate(disc.tracks):
        track.source = sources[index % len(sources)]
    window.use_disc(disc)
    assert window.source.text() == line


def test_a_burner_without_names_says_so_at_the_end(window, run):
    window.use_disc(sample())
    window.burner.outcome = Scene.NO_NAMES
    window.start_burning()
    run(window, at(Stage.READY))
    assert window.more.text().startswith("This burner cannot write names")


def test_choices_close_when_the_laser_starts(window, run):
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.PREPARING))
    assert window.details.speed.isEnabled() and window.details.rehearse.isEnabled()
    run(window, at(Stage.BURNING))
    assert not window.details.speed.isEnabled() and not window.details.rehearse.isEnabled()


CONTRAST = {
    **{"paper": "#000000", "field": "#000000", "on_ink": "#000000", "ink": "#ffffff"},
    **{"quiet": "#ffffff", "ink_soft": "#ffffff", "warn": "#ffffff", "line": "#3ff23f"},
    **{"accent": "#1aebff", "on_accent": "#000000"},
}


def test_windows_settings_are_followed_on_return_to_the_window(window, monkeypatch):
    window.use_disc(sample())
    before = window.headline.font().pixelSize(), window.songs.rows[0].title.font().pixelSize()
    monkeypatch.setattr(theme, "_text_scale", lambda: 2.0)
    monkeypatch.setattr(theme, "_contrast_colors", lambda: CONTRAST)
    QApplication.sendEvent(window, QEvent(QEvent.Type.ActivationChange))
    assert window.songs.rows[0].title.font().pixelSize() == 2 * before[1]
    assert window.headline.font().pixelSize() > 1.5 * before[0]
    assert window.grab().toImage().pixelColor(2, 2).name() == "#000000"


@pytest.mark.parametrize("scale", [1.0, 1.5, 2.25])
@pytest.mark.parametrize("language", ["en", "es"])
def test_nothing_is_cut_with_larger_text(app, window, run, monkeypatch, scale, language):
    monkeypatch.setattr(theme, "_text_scale", lambda: scale)
    QApplication.sendEvent(window, QEvent(QEvent.Type.ActivationChange))
    window.words.language = language
    window.setMinimumSize(0, 0)
    # A small laptop screen, and the strip that only the simulated burner has.
    width, height = (1200, 720) if scale > 1 else (900, 640)
    window.resize(width, height + window.strip.height())
    window.use_disc(sample())
    moments = [(Scene.TWO_BURNERS, Stage.CHOOSING), (Scene.UNPROTECTED, Stage.ASKING)]
    moments += [(Scene.NO_NAMES, Stage.READY), *((problem, Stage.FAILED) for problem in Problem)]
    for outcome, stage in moments:
        window.burner.outcome = outcome
        window.start_burning()
        run(window, at(stage))
        app.processEvents()
        floor = window.saying.height()
        for widget in window.saying.findChildren(QWidget):
            if widget.isVisible() and isinstance(widget, QLabel | QPushButton):
                need = widget.sizeHint()
                if isinstance(widget, QLabel):
                    assert widget.height() >= widget.heightForWidth(widget.width()), outcome
                else:
                    assert widget.width() >= need.width() and widget.height() >= need.height()
                assert widget.geometry().bottom() < floor, (outcome, widget.text())
        assert window.saying.geometry().bottom() <= window.strip.y(), outcome
        window.burner.stop()
        window.progress = Progress(Stage.FAILED)


@pytest.mark.parametrize("language", ["en", "es"])
def test_a_screen_reader_finds_a_name_for_every_control(window, run, language):
    window.words.language = language
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.READY))
    window._toggle_details()
    nameless = []
    for widget in window.findChildren(QWidget):
        if widget.focusPolicy() & Qt.FocusPolicy.TabFocus and widget.window() is window:
            told = QAccessible.queryAccessibleInterface(widget)
            if not told.text(QAccessible.Text.Name):
                nameless.append(widget)
    assert nameless == []
    assert not window.details.open_record.isVisible()  # a pretend burn leaves no record


def test_changes_are_announced(window, run, monkeypatch):
    said = []
    monkeypatch.setattr(QAccessible, "updateAccessibility", lambda event: said.append(event))
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.READY))
    messages = [event.message() for event in said if hasattr(event, "message")]
    assert messages[0].startswith("Fits.")
    assert messages[-1].startswith("Your CD is ready.")
    assert len(messages) < 30  # one for each change, not one for each percent


def test_switching_language_keeps_corrected_names(window):
    window.use_disc(sample())
    window.disc.tracks[0].title = "Blinds"
    window.language.click()
    assert window.burn.text() == "Grabar"
    assert window.songs.rows[0].title.text() == "Blinds"


def orange(window):
    """How many points of the disc have the colour of the laser."""
    picture = window.view.grab().toImage()
    x, y, size = window.view.place
    found = 0
    for step in range(round(size / 2)):
        color = picture.pixelColor(round(x + step), round(y))
        found += color.red() > 170 and color.red() - color.blue() > 80
    return found


@pytest.mark.parametrize("moves", [True, False])
def test_the_edge_is_orange_only_while_the_laser_works(window, run, monkeypatch, moves):
    for module in (cdapp.window, cdapp.disc_view):
        monkeypatch.setattr(module, "motion_allowed", lambda: moves)
    window.use_disc(sample())
    assert orange(window) == 0
    window.start_burning()
    run(window, lambda window: window.burnt > 0.5)
    window.view.settle()
    assert 2 <= orange(window) <= 5 * window.view.place[2] / 120  # a few millimetres
    run(window, at(Stage.READY))
    window._finish.setCurrentTime(window._finish.duration())
    window.refresh()
    window.view.settle()
    assert window.view.heat == 0
    assert orange(window) == 0


def test_a_failure_turns_the_laser_off(window, run):
    window.use_disc(sample())
    window.burner.outcome = Problem.WRITE
    window.start_burning()
    run(window, at(Stage.FAILED))
    assert window.view.heat == 0


def test_with_less_movement_the_edge_is_still(window, run, monkeypatch):
    monkeypatch.setattr(cdapp.window, "motion_allowed", lambda: False)
    window.use_disc(sample())
    window.start_burning()
    run(window, at(Stage.BURNING))
    assert {window._heat() for _ in range(20) if not QTest.qWait(5)} == {1.0}


def test_the_icon_has_every_size_windows_asks_for(app):
    icon = QIcon(str(Path(cdapp.window.__file__).parent / "assets" / ICON))
    assert {16, 24, 32, 48, 256} <= {size.width() for size in icon.availableSizes()}


def change(field, text):
    field.setFocus()
    field.selectAll()
    QTest.keyClick(field, Qt.Key.Key_Backspace)
    field.setText(text)  # keyClicks cannot type Japanese
    field.textEdited.emit(text)


def test_a_name_that_a_cd_cannot_hold_gets_a_field_with_a_suggestion(window):
    window.use_disc(sample())
    first, second = window.songs.rows[:2]
    assert not first.cd_title.isVisible()
    change(second.title, "静かな風景")
    cd = second.cd_title
    assert cd.isVisible() and not first.cd_title.isVisible()
    assert second.title.text() == "静かな風景"
    assert cd.field.text() == "Shizuka na fuukei"
    assert cd.field.accessibleName() == "Name on the CD for 静かな風景"
    change(cd.field, "Rebel view")
    assert cdtext.all_names(window.disc)[2][0] == "Rebel view"
    assert second.title.text() == window.disc.tracks[1].title == "静かな風景"
    change(cd.field, "静か")
    assert cdtext.all_names(window.disc)[2][0] == "Shizuka na fuukei"
    assert cd.refused.text() == "This does not fit either. The CD will say Shizuka na fuukei"
    change(second.title, "Plain")
    assert not cd.isVisible()


def test_an_emptied_field_waits_for_the_person_and_then_fills_itself(window):
    disc = sample()
    disc.tracks[0].title = "メトロノーム"
    window.use_disc(disc)
    field = window.songs.rows[0].cd_title.field
    change(field, "")
    assert field.text() == "" and field.placeholderText() == "Metoronoomu"
    window.artist.setFocus()
    assert field.text() == "Metoronoomu"
    assert disc.tracks[0].cd_title == ""


def test_the_plain_name_follows_the_place_of_the_song(window):
    window.use_disc(sample())
    row = window.songs.rows[2]
    change(row.title, "東京")  # Japanese or Chinese, nobody can tell here
    window.songs.rows[0].leave.click()
    assert row.cd_title.field.text() == ""
    assert row.cd_title.field.placeholderText() == "Track 2"
    row.leave.click()
    assert not row.cd_title.isVisible()
    row.leave.click()
    assert row.cd_title.isVisible()


def test_another_name_can_be_written_with_the_keyboard(window):
    disc = sample()
    disc.tracks[0].title = disc.tracks[3].title = "東京"
    window.use_disc(disc)
    tab_to(window.songs.rows[0].cd_title.field)
    QTest.keyClicks(QApplication.focusWidget(), "Tokyo")
    press(Qt.Key.Key_Return)
    assert QApplication.focusWidget() is window.songs.rows[3].cd_title.field
    assert disc.tracks[0].cd_title == "Tokyo"


def test_one_other_name_serves_every_song_of_an_artist(window):
    disc = sample()
    disc.tracks[0].artist = disc.tracks[5].artist = "椎名林檎"
    window.use_disc(disc)
    rows = window.songs.rows
    assert rows[0].cd_artist.isVisible() and not rows[1].cd_artist.isVisible()
    change(rows[0].cd_artist.field, "Sheena Ringo")
    assert rows[5].cd_artist.field.text() == "Sheena Ringo"
    assert [artist for _, artist in cdtext.all_names(disc)].count("Sheena Ringo") == 2


def test_the_names_of_the_disc_get_the_same_help(window):
    disc = by_one_band()
    disc.title = "東京"
    window.use_disc(disc)
    assert window.cd_title.isVisible() and not window.cd_artist.isVisible()
    change(window.artist, "椎名林檎")
    assert window.cd_artist.isVisible()
    assert "2 names are missing" in window.notice.text()
    change(window.cd_title.field, "Tokyo")
    change(window.cd_artist.field, "Sheena Ringo")
    assert not window.notice.isVisible()
    names = cdtext.all_names(disc)
    assert names[0] == ("Tokyo", "Sheena Ringo")
    assert {artist for _, artist in names} == {"Sheena Ringo"}  # the one on the screen


# Nobody finds out afterwards that a name was changed


def test_nothing_is_said_when_all_names_are_fine(window):
    window.use_disc(sample())
    assert not window.notice.isVisible() and not window.review.isVisible()
    assert window.burn.accessibleDescription() == ""


def test_changed_and_missing_names_are_told_next_to_burn(window):
    disc = sample()
    disc.tracks[1].title = "メトロノーム"
    disc.tracks[4].title = "夢の花"
    window.use_disc(disc)
    assert window.notice.text() == (
        "A CD only holds Latin letters. The program wrote 2 names in its own way, "
        "and it may be wrong."
    )
    change(window.songs.rows[7].title, "שלום")
    change(window.songs.rows[9].title, "")
    assert window.notice.text() == (
        "A CD only holds Latin letters. 2 names are missing, and the CD will say Track 8 and "
        "Track 10. The program wrote 2 names in its own way, and it may be wrong."
    )
    assert window.burn.accessibleDescription() == window.notice.text()
    assert window.burn.isEnabled()
    assert window.notice.mapTo(window, window.notice.rect().topLeft()).y() > (
        window.songs.mapTo(window, window.songs.rect().bottomLeft()).y()
    )


def test_review_goes_to_the_missing_names_first(window):
    disc = sample()
    disc.tracks[1].title, disc.tracks[8].title = "メトロノーム", "שלום"
    window.use_disc(disc)
    tab_to(window.review)
    press(Qt.Key.Key_Return)
    missing = window.songs.rows[8].cd_title.field
    assert window.focusWidget() is missing
    QApplication.processEvents()
    assert (
        window.songs.viewport()
        .rect()
        .contains(missing.mapTo(window.songs.viewport(), missing.rect().center()))
    )
    QTest.keyClicks(missing, "Shalom")
    assert disc.tracks[8].cd_title == "Shalom"
    window.review.click()
    written = window.songs.rows[1].cd_title.field
    assert window.focusWidget() is written
    assert written.selectedText() == "Metoronoomu"
    QTest.keyClicks(written, "Metronome")
    assert not window.review.isVisible()


def test_a_title_left_empty_is_told_too(window):
    window.use_disc(sample())
    change(window.songs.rows[3].title, "")
    assert window.notice.text() == "1 name is missing, and the CD will say Track 4."
    window.review.click()
    assert QApplication.focusWidget() is window.songs.rows[3].title


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_the_notice_leaves_room_for_the_songs(window, monkeypatch, scale):
    monkeypatch.setattr(theme, "_text_scale", lambda: scale)
    theme.follow_windows()
    window._dress()
    disc = sample()
    disc.tracks[0].title, disc.tracks[1].title = "メトロ", "שלום"
    window.use_disc(disc)
    window.resize(900, 688)
    QApplication.processEvents()
    assert window.notice.height() >= window.notice.heightForWidth(window.notice.width())
    assert window.songs.height() > 150
    assert window.burn.mapTo(window, window.burn.rect().bottomLeft()).y() < window.strip.y()


def test_names_too_long_for_a_cd_are_said_before_burning(window):
    disc = sample()
    for track in disc.tracks:
        track.title = "x" * 300
    window.use_disc(disc)
    assert window.notice.text() == (
        f"{len(disc.tracks)} long names do not fit whole on a CD, so they will be cut."
    )
    window.review.click()
    first = window.songs.rows[0].title
    assert window.focusWidget() is first
    for track in disc.tracks[1:]:
        track.title = "Short"
    QTest.keyClicks(first, "Short")
    assert not window.notice.isVisible() and not window.review.isVisible()


# The burner and its disc, before burning


def test_the_burner_and_the_disc_are_told_from_the_first_screen(window):
    assert not window.place.isVisible()  # nothing is known yet
    window.burner.watch()
    assert window.place.text() == "ASUS ready. Put in a blank CD"
    window.burner.seen.emit(Seen(Kind.BLANK, "ASUS", 359_845))
    assert window.place.text() == "Blank CD, 80 minutes"
    window._switch_language()
    assert window.place.text() == "CD vacío, 80 minutos"
    window.use_disc(sample())
    assert window.place.isVisible()
    window.start_burning()
    assert not window.place.isVisible()


def test_a_nameless_burner_is_still_a_burner(window):
    window.burner.seen.emit(Seen(Kind.READY))
    assert window.place.text() == "Burner ready. Put in a blank CD"


def test_no_burner_and_a_burner_with_a_problem_are_different(window):
    window.burner.pretend(Problem.NO_BURNER)
    assert "does not see a CD burner" in window.place.text()
    assert "two USB plugs" in window.place.text()
    window.burner.pretend(Problem.NO_ANSWER)
    assert "sees the burner, but it is not working" in window.place.text()


def test_a_blank_disc_too_small_for_the_music_is_told_before(window):
    window.burner.seen.emit(Seen(Kind.BLANK, "ASUS", 40 * 4500))
    assert window.place.text() == "Blank CD, 40 minutes"
    window.use_disc(sample())
    assert window.place.text() == "Blank CD, 40 minutes. This music needs 50"


def test_the_line_is_read_aloud_when_it_changes(window, monkeypatch):
    said = []
    monkeypatch.setattr(window, "_say", said.append)
    for kind in (Kind.READY, Kind.READING, Kind.USED):
        window.burner.seen.emit(Seen(kind, "ASUS"))
    assert said == ["This CD already has something on it. Put in a blank CD-R"]


@pytest.mark.parametrize("language", ["en", "es"])
@pytest.mark.parametrize("scale", [1.0, 1.5, 2.25])
@pytest.mark.parametrize("size", [(900, 640), (1040, 720), (1600, 1000)])
def test_the_line_never_covers_anything(app, monkeypatch, language, scale, size):
    """In the window that burns, which has no strip at the bottom."""
    monkeypatch.setattr(theme, "_text_scale", lambda: scale)
    theme.follow_windows()
    window = Window(RealBurner(), Words(language))
    window.show()
    for disc in (None, sample(), sample(too_long=True)):
        if disc:
            window.use_disc(disc)
        window.resize(*size)
        for outcome in (None, Problem.NO_BURNER, Problem.NO_ANSWER, Problem.REWRITABLE):
            window._on_seen(in_the_burner(outcome))
            app.processEvents()
            place = window.place.geometry()
            last = [w for w in (*window._sentences(), window.main) if w.isVisible()]
            low = max(w.mapTo(window, w.rect().bottomLeft()).y() for w in last)
            assert low < place.top(), (outcome, low, place)
            assert place.bottom() < window.height()
            assert place.height() >= window.place.heightForWidth(place.width())
            if window.sleeve.isVisible():
                assert place.right() < window.sleeve.x()
    window.close()


# A folder made to break things


def test_the_list_of_songs_never_opens_windows_of_its_own(window):
    """Each one cost Windows some milliseconds, and 99 songs froze the program for ten seconds."""

    class Watcher(QObject):
        opened = []

        def eventFilter(self, widget, event):
            if event.type() == QEvent.Type.Show and widget.isWidgetType() and widget.isWindow():
                self.opened.append(type(widget).__name__)
            return False

    watcher = Watcher()
    QApplication.instance().installEventFilter(watcher)
    disc = by_one_band()
    disc.tracks[0].artist = "Somebody else"
    window.use_disc(disc)
    QApplication.processEvents()
    QApplication.instance().removeEventFilter(watcher)
    assert watcher.opened == []


def test_a_name_is_never_read_as_a_web_page(window):
    disc = sample()
    disc.tracks[0].title = "<b>Fish</b> & <img src=x>"
    window.use_disc(disc)
    tip = window.songs.rows[0].leave.toolTip()
    shown = QTextDocument()
    shown.setHtml(tip)  # as Qt does when a tip begins like a web page
    assert shown.toPlainText() == "Leave out <b>Fish</b> & <img src=x>"
    assert window.songs.rows[0].leave.accessibleName() == "Leave out <b>Fish</b> & <img src=x>"


def test_the_formats_have_names_that_people_know(window):
    disc = sample()
    for track, codec in zip(disc.tracks, ("adpcm_ms", "adpcm_ima_wav", "wmav2"), strict=False):
        track.source = Source(codec, 44100, 2, 0)
    window.use_disc(disc)
    assert "ADPCM" in window.source.text()
    assert "_" not in window.source.text()


def test_a_very_long_name_does_not_take_the_place_of_the_disc(window, run):
    disc = sample()
    disc.tracks[0].title = "A name that goes on " * 20
    disc.tracks[1].title = "x" * 2000
    window.use_disc(disc)
    window.start_burning()
    run(window, lambda w: w.progress.stage is Stage.PREPARING)
    assert len(window.hint.text()) < 120
    run(window, lambda w: w.progress.stage is Stage.BURNING and w.burnt > 0.01)
    assert window.headline.text().startswith("A name that goes on A name")
    assert window.headline.text().endswith("…")
    assert len(window.headline.text()) <= 80
    window._on_progress(Progress(Stage.FAILED, problem=Problem.SONG, name="x" * 2000))
    assert len(window.hint.text()) < 400
