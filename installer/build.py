"""Make the Windows installer, from the source to one .exe:

    uv run --locked --group installer python installer/build.py

The first time it downloads cdrdao, ffmpeg and Inno Setup, and checks them against parts.toml.
"""

import argparse
import fnmatch
import hashlib
import importlib.util
import io
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
HERE, WORK, OUT = ROOT / "installer", ROOT / "build" / "installer", ROOT / "dist"
APP = WORK / "app"  # what will be installed, file by file
PARTS = tomllib.loads((HERE / "parts.toml").read_text(encoding="utf-8"))
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

sys.path.insert(0, str(ROOT / "src"))
from carried import add_licences  # noqa: E402

from cdapp.brand import ICON, NAME  # noqa: E402

# The sides of the corner of the setup window at 100 %, 125 %, 150 % and so on until 250 %, as its
# manual gives them.
SIDES = (58, 77, 97, 116, 124, 143, 159)
# And the width and height of the left side of its last page.
LAST = ((202, 386), (269, 515), (336, 643), (403, 772), (430, 824), (498, 953), (534, 1022))

# What Qt brings to speak to the network or to draw with a graphics card. The program does neither.
NOT_PYTHON = ("PySide6.QtNetwork",)
NOT_QT = (
    *("opengl32sw.dll", "Qt6Network.dll", "Qt6Qml*.dll", "Qt6Quick*.dll", "Qt6Pdf.dll"),
    *("plugins/tls", "plugins/networkinformation", "plugins/generic", "translations"),
    *("plugins/platforminputcontexts", "plugins/platforms/qdirect2d.dll"),
)
OPENSSL = ("libcrypto-3-x64.dll", "libssl-3-x64.dll")


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(url: str, checksum: str, file: Path) -> Path:
    """Only the first time. What does not match its checksum is never used."""
    if not file.exists():
        print(f"downloading {file.name}", flush=True)
        file.parent.mkdir(parents=True, exist_ok=True)
        half = file.with_name(file.name + ".part")
        asking = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(asking, timeout=60) as source, half.open("wb") as target:
            shutil.copyfileobj(source, target)
        half.replace(file)
    if (found := sha256(file)) != checksum:
        raise SystemExit(f"{file} has the checksum {found}, and {checksum or 'one'} was expected")
    return file


def fetch(part: dict) -> Path:
    return download(part["url"], part["sha256"], WORK / "downloads" / part["url"].rsplit("/", 1)[1])


def freeze() -> None:
    """Python, Qt, the names libraries and the program, in one folder."""
    import PyInstaller.__main__

    about = WORK / "version.txt"
    about.write_text(version_resource(), encoding="utf-8")
    PyInstaller.__main__.run(
        [
            *("--noconfirm", "--onedir", "--windowed", "--log-level", "WARN"),
            "--disable-windowed-traceback",
            *("--name", NAME, "--icon", str(ROOT / "src" / "cdapp" / "assets" / ICON)),
            *("--version-file", str(about), "--paths", str(ROOT / "src")),
            *("--add-data", f"{ROOT / 'src' / 'cdapp' / 'assets'};cdapp/assets"),
            *("--collect-data", "pykakasi", "--collect-data", "anyascii"),
            *(word for name in NOT_PYTHON for word in ("--exclude-module", name)),
            *("--workpath", str(WORK / "pyinstaller"), "--specpath", str(WORK)),
            *("--distpath", str(WORK / "frozen"), str(ROOT / "src" / "cdapp" / "start.py")),
        ]
    )
    shutil.rmtree(APP, ignore_errors=True)
    (WORK / "frozen" / NAME).replace(APP)
    qt = APP / "_internal" / "PySide6"
    for path in [found for pattern in NOT_QT for found in qt.glob(pattern)]:
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    for name in OPENSSL:  # Qt asks for the same names, and any program of this PC can have them
        shutil.copyfile(Path(sys.base_prefix, "DLLs", name), APP / "_internal" / name)
    nothing_missing(WORK / "pyinstaller" / NAME / f"warn-{NAME}.txt")


def nothing_missing(told: Path) -> None:
    """PyInstaller only writes down what it leaves out. Most of it is for other systems, and this
    Python does not have it either. What this Python does have must be inside."""
    names = set(re.findall(r"^\w+ module named '?([\w.]+)", told.read_text("utf-8"), re.M))
    left_out = sorted(name for name in names - set(NOT_PYTHON) if available(name))
    if left_out:
        raise SystemExit(f"left out of the package: {', '.join(left_out)}")


def available(name: str) -> bool:
    """In a file of its own. The modules that live inside Python's own library are always there."""
    try:
        found = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    return found is not None and found.origin not in ("frozen", "built-in")


def version_resource() -> str:
    numbers = tuple(int(part) for part in VERSION.split(".")) + (0,)
    texts = {"ProductName": NAME, "FileDescription": NAME, "FileVersion": VERSION}
    texts |= {"ProductVersion": VERSION, "LegalCopyright": "GPL-3.0-or-later"}
    table = ", ".join(f"StringStruct({key!r}, {text!r})" for key, text in texts.items())
    return (
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
        f"StringFileInfo([StringTable('040904B0', [{table}])]),"
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])"
    )


def add_tools() -> None:
    for name in ("cdrdao", "ffmpeg"):
        target = APP / "tools" / name
        target.mkdir(parents=True)
        with zipfile.ZipFile(fetch(PARTS[name])) as archive:
            for entry in archive.namelist():
                if any(fnmatch.fnmatch(entry, pattern) for pattern in PARTS[name]["take"]):
                    (target / Path(entry).name).write_bytes(archive.read(entry))


def compiler() -> Path:
    folder = WORK / f"innosetup-{PARTS['innosetup']['version']}"
    if not (folder / "ISCC.exe").exists():
        options = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/CURRENTUSER", "/PORTABLE=1"]
        subprocess.run([fetch(PARTS["innosetup"]), *options, f"/DIR={folder}"], check=True)
    return folder / "ISCC.exe"


def symbols() -> Path:
    """The symbol for the corner of the setup window, and for the side of its last page.

    Inno puts a square against the right edge of the window, 58 pixels wide at 100 %. The symbol is
    smaller than the square, level with the two lines of the title and with the last button. Each
    size is drawn apart, because a picture that is stretched is not sharp.
    """
    made = WORK / "symbols"
    (made / "last").mkdir(parents=True, exist_ok=True)
    for name, kind in (("light", "claro"), ("dark", "oscuro")):
        drawing = QSvgRenderer(str(ROOT / "brand" / "logo" / "svg" / f"simbolo-{kind}.svg"))
        drawing.setViewBox(QRectF(9, 9, 237, 237))  # without the margin it has around it

        def draw(file: Path, width: int, height: int, left: int, top: int, size: int) -> None:
            image = QImage(width, height, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            drawing.render(painter, QRectF(left, top, size, size))  # noqa: B023
            painter.end()
            image.save(str(file))

        for side in SIDES:
            size, air = round(side * 28 / 58), round(side * 10 / 58)
            top = round(side * 25 / 58 - size / 2)
            draw(made / f"{name}-{side}.png", side, side, side - air - size, top, size)
        for width, height in LAST:
            size = round(width * 0.56)
            left, top = (width - size) // 2, (height - size) // 2
            draw(made / "last" / f"{name}-{width}.png", width, height, left, top, size)
    return made


def pack(
    version: str = VERSION, out: Path = OUT, compression: str = "lzma2/max", identity: str = ""
) -> Path:
    """One .exe from the folder. The check makes an older and quicker one with it, and one that
    Windows takes for another program."""
    made = out / f"{NAME}-{version}-setup.exe"
    values = {"Name": NAME, "Version": version, "Source": APP, "Compression": compression}
    values |= {"Icon": ROOT / "src" / "cdapp" / "assets" / ICON, "Symbols": symbols()}
    values["Largest"] = SIDES[-1]
    values |= {"Identity": identity} if identity else {}
    defined = [f"/D{key}={value}" for key, value in values.items()]
    script = HERE / "installer.iss"
    subprocess.run([compiler(), "/Qp", *defined, f"/O{out}", f"/F{made.stem}", script], check=True)
    return made


def own_source() -> str:
    """Leave the source of this program with that of the others. Returns the commit it is from."""

    def git(*words: str) -> str:
        done = subprocess.run(["git", "-C", ROOT, *words], check=True, capture_output=True)
        return done.stdout.decode().strip()

    commit = git("rev-parse", "--short=12", "HEAD")
    if git("status", "--porcelain"):
        print("there are changes outside any commit: this one is only to try")
        return f"{commit} with changes"
    (OUT / "sources").mkdir(parents=True, exist_ok=True)
    git(
        "archive", f"--prefix={NAME}/", "-o", str(OUT / "sources" / f"{NAME}-{VERSION}.zip"), commit
    )
    return commit


def pack_sources(commit: str) -> Path:
    """All that has to be offered as source code, in one file beside the installer."""
    made = OUT / f"{NAME}-{VERSION}-sources.tar"
    note = (
        f"The source code of {NAME} {VERSION}, commit {commit}, and of the free programs that its\n"
        "installer carries, each at the version that it carries. Nobody needs it to use the\n"
        "program. The licences are in the folder `licences` of the installed program.\n\n"
        f"El código fuente de {NAME} {VERSION} y de los programas libres que trae su instalador.\n"
        "No hace falta para usar el programa.\n"
    ).encode()

    def anonymous(entry: tarfile.TarInfo) -> tarfile.TarInfo:
        entry.uid = entry.gid = 0
        entry.uname = entry.gname = ""
        return entry

    top = f"{NAME}-{VERSION}-sources"
    older = {file.name for file in (OUT / "sources").glob(f"{NAME}-*.zip")}
    with tarfile.open(made, "w") as tar:
        entry = tarfile.TarInfo(f"{top}/READ ME.txt")
        entry.size = len(note)
        tar.addfile(entry, io.BytesIO(note))
        for file in sorted((OUT / "sources").rglob("*")):
            if file.is_file() and (file.name not in older or file.name == f"{NAME}-{VERSION}.zip"):
                inside = file.relative_to(OUT / "sources").as_posix()
                tar.add(file, f"{top}/{inside}", filter=anonymous)
    return made


def megabytes(path: Path) -> str:
    files = path.rglob("*") if path.is_dir() else [path]
    return f"{sum(file.stat().st_size for file in files if file.is_file()) / 1e6:.0f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="a larger .exe in less time, to try")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument(
        "--freeze-only",
        action="store_true",
        help="prepare build/installer/app without packing the setup .exe",
    )
    stage.add_argument(
        "--pack-only",
        action="store_true",
        help="pack the already prepared build/installer/app into the setup .exe",
    )
    args = parser.parse_args()
    quick = args.quick
    python = PARTS["python"]
    if sha256(Path(sys.base_prefix, "python313.dll")) != python["library"]:
        raise SystemExit(f"parts.toml asks for the Python {python['version']} that uv installs")
    WORK.mkdir(parents=True, exist_ok=True)
    if not args.pack_only:
        freeze()
        add_tools()
        commit = own_source()
        add_licences(APP, ROOT, NAME, f"{VERSION}, commit {commit},", PARTS, sha256)
        shutil.copyfile(compiler().parent / "license.txt", APP / "licences" / "Inno Setup.txt")
        if args.freeze_only:
            app_exe = APP / f"{NAME}.exe"
            print(f"{app_exe}\ncommit {commit}\nsha256 {sha256(app_exe)}")
            return
    else:
        if not (APP / f"{NAME}.exe").exists():
            raise SystemExit("run build.py --freeze-only first")
        commit = own_source()
    made = pack(compression="zip/1") if quick else pack()
    shutil.copy(ROOT / "docs" / "para-quien-lo-instala.txt", OUT)
    if not quick and "changes" not in commit:
        sources = pack_sources(commit)
        print(f"{sources}\n{megabytes(sources)}\nsha256 {sha256(sources)}")
    print(f"{made}\ncommit {commit}")
    print(f"{megabytes(made)} to send, {megabytes(APP)} installed\nsha256 {sha256(made)}")


if __name__ == "__main__":
    main()
