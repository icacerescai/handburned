"""Draw every state of the window to PNG files, without opening a window."""

import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication  # noqa: E402

from cdapp.burning import Problem, Stage  # noqa: E402
from cdapp.samples import sample  # noqa: E402
from cdapp.simulator import TICK, Scene, SimulatedBurner  # noqa: E402
from cdapp.theme import load_font  # noqa: E402
from cdapp.watch import Kind, Seen  # noqa: E402
from cdapp.window import Window  # noqa: E402
from cdapp.words import Words  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/pictures")


def main() -> None:
    app = QApplication([])
    load_font()
    OUT.mkdir(parents=True, exist_ok=True)

    def window(language: str) -> Window:
        made = Window(SimulatedBurner(), Words(language))
        made.resize(1040, 720)  # the pretend screen is smaller than any real one
        made.show()
        return made

    def save(shown: Window, name: str) -> None:
        shown.view.settle()
        app.processEvents()
        shown.grab().save(str(OUT / f"{name}.png"))
        print(OUT / f"{name}.png")

    def until(shown: Window, name: str, reached) -> None:
        """Advance the burner and the picture by hand, without waiting for the clock."""
        shown.burner._timer.stop()
        while not reached(shown):
            shown.burner.advance()
            shown._beat.stop()
            if shown.progress.stage is Stage.BURNING:
                shown.pace.tick(TICK / 1000 * shown.burner.faster)
                shown._fill(shown.pace.shown)
        shown._finish.setCurrentTime(shown._finish.duration())
        save(shown, name)

    def at(stage: Stage):
        return lambda shown: shown.progress.stage is stage

    en, es = window("en"), window("es")
    for shown, language in ((en, "en"), (es, "es")):
        shown.burner.seen.emit(Seen(Kind.READY, "ASUS"))
        save(shown, f"1-choose-{language}")
    en.burner.pretend(Problem.NO_BURNER)
    save(en, "1-choose-no-burner-en")
    for shown in (en, es):
        shown.burner.pretend(None)
    es.use_disc(sample(language="es"))
    es.songs.rows[5].title.setFocus()
    save(es, "2-disc-fits-es")
    en.use_disc(sample(too_long=True, language="en"))
    save(en, "2-disc-too-long-en")
    es.start_burning()
    until(es, "3-burn-01-waiting-es", at(Stage.WAITING))
    until(es, "3-burn-02-preparing-es", lambda shown: shown.progress.song == 4)
    until(es, "3-burn-03-song-2-es", lambda shown: shown.burnt > 0.1)
    until(es, "3-burn-04-song-9-es", lambda shown: shown.burnt > 0.62)
    es._toggle_details()
    save(es, "3-burn-05-details-es")
    es._toggle_details()
    until(es, "3-burn-06-checking-es", at(Stage.VERIFYING))
    until(es, "3-burn-07-ready-es", at(Stage.READY))
    en.use_disc(sample(language="en"))
    en.strip.outcome.setCurrentIndex(en.strip.outcome.findData(Scene.TWO_BURNERS))
    en.start_burning()
    until(en, "3-burn-choose-burner-en", at(Stage.CHOOSING))
    en.side.click()
    en.strip.outcome.setCurrentIndex(en.strip.outcome.findData(Scene.UNPROTECTED))
    en.start_burning()
    until(en, "3-burn-no-protection-en", at(Stage.ASKING))
    en.side.click()
    en.strip.outcome.setCurrentIndex(en.strip.outcome.findData(Problem.WRITE))
    en.start_burning()
    until(en, "3-burn-failed-en", at(Stage.FAILED))
    en.resize(900, 640)
    save(en, "small-failed-en")
    en.use_disc(sample(too_long=True, language="en"))
    save(en, "small-disc-en")


main()
