"""Make the Windows installer, from the source to one .exe:

    uv run --locked --group installer python installer/build.py

The first time it downloads cdrdao, ffmpeg and Inno Setup, and checks them against parts.toml.
"""

import argparse
import fnmatch
import hashlib
import importlib.util
import platform
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE, WORK, OUT = ROOT / "installer", ROOT / "build" / "installer", ROOT / "dist"
APP = WORK / "app"  # what will be installed, file by file
PARTS = tomllib.loads((HERE / "parts.toml").read_text(encoding="utf-8"))
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

sys.path.insert(0, str(ROOT / "src"))
from carried import add_licences  # noqa: E402

from cdapp.brand import ICON, NAME  # noqa: E402

# What Qt brings to speak to the network or to draw with a graphics card. The program does neither.
NOT_PYTHON = ("PySide6.QtNetwork",)
NOT_QT = (
    *("opengl32sw.dll", "Qt6Network.dll", "Qt6Qml*.dll", "Qt6Quick*.dll", "Qt6Pdf.dll"),
    *("plugins/tls", "plugins/networkinformation", "plugins/generic", "translations"),
    *("plugins/platforminputcontexts", "plugins/platforms/qdirect2d.dll"),
    *("../libcrypto-3-x64.dll", "../libssl-3-x64.dll"),  # Qt's own copy; Python has another
)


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


def pack(version: str = VERSION, out: Path = OUT, compression: str = "lzma2/max") -> Path:
    """One .exe from the folder. The check makes an older and quicker one with it."""
    made = out / f"{NAME}-{version}-setup.exe"
    values = {"Name": NAME, "Version": version, "Source": APP, "Compression": compression}
    values |= {"Icon": ROOT / "src" / "cdapp" / "assets" / ICON, "Logo": ROOT / "brand" / "logo"}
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


def megabytes(path: Path) -> str:
    files = path.rglob("*") if path.is_dir() else [path]
    return f"{sum(file.stat().st_size for file in files if file.is_file()) / 1e6:.0f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="a larger .exe in less time, to try")
    quick = parser.parse_args().quick
    if platform.python_version() != PARTS["python"]:
        raise SystemExit(f"parts.toml asks for Python {PARTS['python']}, for the one that goes in")
    WORK.mkdir(parents=True, exist_ok=True)
    freeze()
    add_tools()
    commit = own_source()
    add_licences(APP, ROOT, NAME, f"{VERSION}, commit {commit},", PARTS, sha256)
    shutil.copyfile(compiler().parent / "license.txt", APP / "licences" / "Inno Setup.txt")
    made = pack(compression="zip/1") if quick else pack()
    shutil.copy(ROOT / "docs" / "para-quien-lo-instala.txt", OUT)
    print(f"{made}\ncommit {commit}")
    print(f"{megabytes(made)} to send, {megabytes(APP)} installed\nsha256 {sha256(made)}")


if __name__ == "__main__":
    main()
