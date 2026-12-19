"""Where the installed program starts. If it cannot, it says so in plain words.

Nothing that could be missing is loaded outside `try`, so whatever goes wrong ends in a file.
"""

import ctypes
import os
import sys
import traceback
from pathlib import Path

from cdapp.brand import NAME

SPANISH = 0x0A
FAILED = (
    "{name} could not open. Install it again: your music and your CDs are not affected.\n\n"
    "If it happens again, send this file to the person who gave you {name}:\n{file}",
    "{name} no pudo abrirse. Volvé a instalarlo: tu música y tus CD no se ven afectados.\n\n"
    "Si vuelve a pasar, mandale este archivo a la persona que te dio {name}:\n{file}",
)


def start() -> int:
    try:
        from cdapp.__main__ import main

        return main()
    except Exception:
        told = write_down(traceback.format_exc())
        if "--check" not in sys.argv:  # nobody is looking at the screen
            spanish = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == SPANISH
            text = FAILED[spanish].format(name=NAME, file=told)
            ctypes.windll.user32.MessageBoxW(None, text, NAME, 0x10)  # an error, with one button
        return 1


def write_down(what: str) -> Path:
    """Beside the records of the burns. The person's own folder is nobody's business."""
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home(), NAME, "records")
    file = folder / "could-not-open.txt"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        file.write_text(what.replace(str(Path.home()), "~"), encoding="utf-8")
    except OSError:
        pass
    return file


if __name__ == "__main__":
    raise SystemExit(start())
