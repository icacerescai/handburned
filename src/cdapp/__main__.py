import argparse
import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .brand import ICON, NAME
from .opening import STRIP, Home
from .theme import follow_windows, load_font, scaled

# Nothing heavy is imported up here: the opening would have to wait for it.


def load(simulated: bool):
    """Read the program, in a thread. What it returns builds the window, in the window's thread."""
    from .burner import RealBurner
    from .simulator import SimulatedBurner
    from .window import Window
    from .words import Words

    def build(home, breathe):
        load_font()
        breathe()
        burner = SimulatedBurner() if simulated else RealBurner()
        window = Window(burner, Words(), home, breathe)
        burner.watch()
        return window

    return build


def main() -> int:
    parser = argparse.ArgumentParser(prog=NAME)
    parser.add_argument("--simulated", action="store_true", help="never touch a drive")
    chosen, rest = parser.parse_known_args()
    # Without a name of its own, the taskbar would show Python's icon.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)
    app = QApplication([sys.argv[0], *rest])
    app.setApplicationName(NAME)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / ICON)))
    follow_windows()
    home = Home(lambda: load(chosen.simulated), scaled(STRIP) if chosen.simulated else 0)
    home.begin()
    code = app.exec()
    if home.failure:
        raise home.failure
    return code


if __name__ == "__main__":
    from cdapp.start import start

    raise SystemExit(start())
