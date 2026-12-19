"""Turn the drawing of the logo in brand/animacion into numbers that the program can paint.

Run it again if that drawing changes. It writes src/cdapp/drawing.py.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / "brand" / "animacion" / "trazo-claro.svg"
PROGRAM = ROOT / "src" / "cdapp" / "drawing.py"


def read(svg: str) -> str:
    """The text of drawing.py. Every moment of the original has its numbers."""

    def outline(name: str) -> str:
        return re.search(rf'id="{name}"[^>]*>(?:<path )?.*?d="([^"]+)"', svg)[1]

    def route(name: str) -> list[tuple[float, float]]:
        path = re.search(rf'<path id="{name}" d="M([^"]+)"', svg)[1]
        return [tuple(map(float, point.split())) for point in path.split("L")]

    def moments(name: str, value: str) -> dict[float, tuple[float, ...]]:
        rows = re.search(rf"@keyframes {name}{{(.*?}})}}", svg)[1]
        found = re.findall(rf"([\d.]+)%{{{value}}}", rows)
        return {float(row[0]): tuple(map(float, row[1:])) for row in found}

    length = {
        name: float(re.search(rf"\.{name}{{stroke-dasharray:([\d.]+) ", svg)[1]) for name in "sl"
    }
    written = {
        name: [(at, round(length[name] - left, 2)) for at, (left,) in rows.items()]
        for name in "sl"
        for rows in [moments(name, r"stroke-dashoffset:([\d.]+)")]
    }
    laser = moments("go", r"transform:translate\(([\d.]+)px,([\d.]+)px\)")
    seconds = float(re.search(r"\.laser{animation:go ([\d.]+)s", svg)[1])
    values = {
        "SECONDS": seconds,
        "STEM_OUTLINE": outline("sc"),
        "LINE_OUTLINE": outline("lc"),
        "DISC": outline("rc"),
        "H": outline("hc"),
        "STEM": route("sp"),
        "LINE": route("lp"),
        "STEM_WRITTEN": written["s"],
        "LINE_WRITTEN": written["l"],
        "LASER": [(at, *where) for at, where in laser.items()],
    }
    lines = [
        '"""The drawing of the logo, from brand/animacion/trazo-claro.svg by scripts/drawing.py.',
        "",
        "Shapes are in the 256 box of the logo. Moments are in hundredths of SECONDS: how far each",
        "stroke has been written, and where the laser is.",
        '"""',
        "",
        "# ruff: noqa: E501",
        "# fmt: off",
        *(f"{name} = {value!r}".replace("'", '"') for name, value in values.items()),
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    PROGRAM.write_text(read(DRAWING.read_text("utf-8")), "utf-8", newline="\n")
