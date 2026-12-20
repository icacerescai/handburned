"""Gather the source code that has to travel with the installer, and the licences inside ffmpeg.

    uv run --locked --group installer python installer/sources.py

Put what it leaves in `dist/sources` wherever the installer is offered. It also writes the texts of
`installer/licences/ffmpeg`, which are kept in the repository. It can be stopped and run again.
"""

import io
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

from build import HERE, OUT, PARTS, download

SOURCES, TEXTS = OUT / "sources", HERE / "licences" / "ffmpeg"
LICENCE = re.compile(r"(licen[cs]e|copying|copyright|notice|patents|unlicense)", re.I)
CODE = {".c", ".h", ".cc", ".cpp", ".hpp", ".py", ".rs", ".js", ".sh", ".in", ".cmake", ".html"}
DEEPEST = 3  # folders; below that they are of tests and examples
CRATES = "https://static.crates.io/crates/{name}/{name}-{version}.crate"


def revisions() -> list[tuple[str, ...]]:
    lines = (HERE / "ffmpeg-parts.txt").read_text("utf-8").splitlines()
    return [tuple(line.split()) for line in lines if not line.startswith("#")]


def checkout(repository: str, revision: str, folder: Path) -> None:
    def git(*words: str) -> None:
        quiet = ["-c", "advice.detachedHead=false", "-c", "core.autocrlf=false"]
        command = ["git", "-C", str(folder), *quiet, "-c", "core.longpaths=true", *words]
        subprocess.run(command, check=True, capture_output=True, timeout=900)

    git("init", "-q")
    git("remote", "add", "origin", repository)
    git("fetch", "-q", "--depth", "1", "origin", revision)
    git("checkout", "-q", "FETCH_HEAD")
    if (folder / ".gitmodules").exists():
        git("submodule", "update", "-q", "--init", "--recursive", "--depth", "1")


def from_subversion(repository: str, revision: str, folder: Path) -> None:
    """Its server also shows each folder of a revision as a page with links."""

    def read(where: str) -> bytes:
        page = f"{repository}/{where}?p={revision}"
        with urllib.request.urlopen(page, timeout=60) as answer:
            return answer.read()

    folders = [""]
    while folders:
        inside = folders.pop()
        (folder / inside).mkdir(exist_ok=True)
        for link in re.findall(r'<li><a href="([^"?]+)', read(inside).decode("utf-8")):
            if link.startswith(("..", "/")) or ":" in link:
                continue
            if link.endswith("/"):
                folders.append(inside + link)
            else:
                (folder / inside / unquote(link)).write_bytes(read(inside + link))


def gather(name: str, repository: str, revision: str, used: str = "") -> str:
    archive = SOURCES / "ffmpeg" / f"{name}-{revision[:12]}.tar.gz"
    text = TEXTS / f"{name}.txt"
    if archive.exists() and text.exists():
        return ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        folder = Path(place)
        (from_subversion if "svn" in repository else checkout)(repository, revision, folder)
        texts = (licences(folder) or in_headers(folder)) + crates(name, folder)
        half = archive.with_suffix(".part")
        with tarfile.open(half, "w:gz", compresslevel=6) as packed:
            packed.add(folder / used, archive.name.removesuffix(".tar.gz"), filter=without_git)
        for path in folder.rglob("*"):  # git leaves its files read-only
            if path.is_file() and not path.is_symlink():
                path.chmod(stat.S_IWRITE)
    if not texts:
        return f"{name}: no licence found"
    text.write_text(once(texts), encoding="utf-8", newline="\n")
    half.replace(archive)
    return ""


def without_git(entry: tarfile.TarInfo) -> tarfile.TarInfo | None:
    return None if ".git" in entry.name.split("/") else entry


def licences(folder: Path) -> list[tuple[str, str]]:
    found = []
    for path in sorted(folder.rglob("*")):
        inside = path.relative_to(folder)
        named = LICENCE.search(path.name) or "LICENSES" in inside.parts[:-1]
        if not named or path.suffix.lower() in CODE or ".git" in inside.parts:
            continue
        if len(inside.parts) <= DEEPEST and path.is_file():
            found.append((inside.as_posix(), path.read_text("utf-8", errors="replace")))
    return found


def in_headers(folder: Path) -> list[tuple[str, str]]:
    """Some projects have their licence only at the top of each file."""
    found = []
    for path in sorted(folder.rglob("*.h")):
        top = re.match(r"\s*/\*.*?\*/", path.read_text("utf-8", errors="replace"), re.S)
        if top and re.search(r"permission|licen[cs]e", top[0], re.I):
            found.append((path.relative_to(folder).as_posix(), top[0]))
    return found


def crates(name: str, folder: Path) -> list[tuple[str, str]]:
    """Libraries in Rust carry others, which their lock file pins."""
    lock = folder / "Cargo.lock"
    if not lock.exists():
        return []
    found = []
    for crate in tomllib.loads(lock.read_text("utf-8"))["package"]:
        if "checksum" not in crate:
            continue  # its own
        url = CRATES.format(**crate)
        file = SOURCES / "ffmpeg" / f"{name}-crates" / url.rsplit("/", 1)[1]
        download(url, crate["checksum"], file)
        with tarfile.open(file) as packed:
            for entry in packed.getmembers():
                parts = entry.name.split("/")
                if entry.isfile() and len(parts) == 2 and LICENCE.search(parts[1]):
                    text = io.TextIOWrapper(packed.extractfile(entry), "utf-8", errors="replace")
                    found.append((entry.name, text.read()))
    return found


def inside_qt() -> None:
    """Qt is a few libraries of others too. Their texts are in its source."""
    file = HERE / "licences" / "qt" / "inside Qt.txt"
    if file.exists():
        return
    found = []
    for module in ("qtbase", "qtsvg", "qtimageformats"):
        with tarfile.open(next(SOURCES.glob(f"{module}-*"))) as packed:
            for entry in packed:
                name = entry.name.split("/", 1)[-1]
                if "3rdparty" in name and LICENCE.search(name.rsplit("/", 1)[-1]):
                    if entry.isfile() and Path(name).suffix.lower() not in CODE:
                        text = packed.extractfile(entry).read().decode("utf-8", "replace")
                        found.append((f"{module}/{name}", text))
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(once(found), encoding="utf-8", newline="\n")


def once(texts: list[tuple[str, str]]) -> str:
    """Each text one time, below the names of all the files that had it."""
    same: dict[str, list[str]] = {}
    for name, text in texts:
        same.setdefault("\n".join(map(str.rstrip, text.strip().splitlines())), []).append(name)
    return "\n\n".join(f"==== {', '.join(names)}\n\n{text}" for text, names in same.items()) + "\n"


def main() -> None:
    (SOURCES / "ffmpeg").mkdir(parents=True, exist_ok=True)
    TEXTS.mkdir(parents=True, exist_ok=True)
    problems = []

    def attempt(part: tuple[str, ...]) -> None:
        try:
            problem = gather(*part)
        except (subprocess.SubprocessError, OSError, tarfile.TarError) as error:
            said = getattr(error, "stderr", b"") or b""
            problem = f"{part[0]}: {error} {said.decode('utf-8', 'replace')[-300:]}"
        print(problem or f"{part[0]} is there", flush=True)
        if problem:
            problems.append(problem)

    for source in PARTS["sources"].values():
        download(source["url"], source["sha256"], SOURCES / source["url"].rsplit("/", 1)[1])
    inside_qt()
    with ThreadPoolExecutor(3) as several:
        list(several.map(attempt, revisions()))
    current = {f"{name}-{revision[:12]}.tar.gz" for name, _, revision, *_ in revisions()}
    for archive in (SOURCES / "ffmpeg").glob("*.tar.gz"):
        if archive.name not in current:
            problems.append(f"{archive.name}: of another version, take it out of {archive.parent}")
    shutil.copyfile(HERE / "ffmpeg-parts.txt", SOURCES / "ffmpeg" / "README.txt")
    if problems:
        sys.exit("\n".join(["", "still missing:", *problems]))


if __name__ == "__main__":
    main()
