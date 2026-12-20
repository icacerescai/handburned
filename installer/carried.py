"""What the installer carries, with version, licence, origin and checksum, and all the licences."""

import re
import shutil
import ssl
import sys
import tomllib
from importlib import metadata
from pathlib import Path

PYTHON = ("pyside6-essentials", "shiboken6", "pykakasi", "jaconv", "deprecated", "wrapt")
PYTHON += ("anyascii", "pyinstaller")
IN_CDRDAO = {  # file beside cdrdao.exe: package of MSYS2, licence
    "msys-2.0.dll": ("msys2-runtime 3.6.5-1", "LGPL-3.0-or-later, with the Cygwin exception"),
    "msys-gcc_s-seh-1.dll": ("gcc-libs 15.2.0-1", "GPL-3.0-or-later, with the GCC exception"),
    "msys-stdc++-6.dll": ("gcc-libs 15.2.0-1", "GPL-3.0-or-later, with the GCC exception"),
    "msys-iconv-2.dll": ("libiconv 1.18-1", "LGPL-2.1-or-later"),
}
TOP = """# What {name} carries

{name} {version} is free software, under the GPL-3.0-or-later. These are the parts of others that
travel with it. Their licences are in this folder. The source code of all of them is offered by
whoever gave you the installer, in the file of sources that goes with it.

{name} es software libre. Estas son las partes de otros que trae. Sus licencias están en esta
carpeta. El código fuente de todas lo ofrece quien te dio el instalador, en el archivo
`sources` que lo acompaña.
"""


def wheels(root: Path) -> dict[str, dict]:
    """The file of each Python package for this PC, as uv.lock pins it."""
    found = {}
    for package in tomllib.loads((root / "uv.lock").read_text("utf-8"))["package"]:
        for wheel in package.get("wheels", []):
            file = wheel["url"].rsplit("/", 1)[1]
            fits = "win_amd64" in file and re.search(r"-cp313-cp313-|-abi3-|-none-", file)
            if fits or file.endswith("-none-any.whl"):
                found[package["name"]] = wheel
    return found


def licence_of(text: str) -> str:
    """A short name for a text, to find one's way. The text itself is what counts."""
    marks = {
        "GPL-3.0": r"^\s*GNU GENERAL PUBLIC LICENSE\s+Version 3",
        "GPL-2.0": r"^\s*GNU GENERAL PUBLIC LICENSE\s+Version 2",
        "LGPL-3.0": r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 3",
        "LGPL-2.1": r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 2\.1",
        "LGPL-2.0": r"GNU LIBRARY GENERAL PUBLIC LICENSE\s+Version 2",
        "MPL-2.0": r"Mozilla Public License,? Version 2\.0",
        "Apache-2.0": r"Apache License\s+Version 2\.0",
        "BSD": r"Redistributions? (and use )?(of|in) source",
        "MIT": r"Permission is hereby granted, free of charge",
        "ISC": r"Permission to use, copy, modify,? and(/or)? distribute",
        "zlib": r"This software is provided 'as-is', without any express",
        "BSL-1.0": r"Boost Software License",
    }
    return ", ".join(name for name, mark in marks.items() if re.search(mark, text, re.M | re.I))


def table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    lines = [head, ("---",) * len(head), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines) + "\n"


def add_licences(app: Path, root: Path, name: str, version: str, parts: dict, sha256) -> None:
    here, target, python = root / "installer", app / "licences", parts["python"]
    shutil.copytree(here / "licences", target)
    inside = app / "_internal"
    shutil.copyfile(root / "LICENSE", target / f"{name}, GPL-3.0.txt")
    shutil.copyfile(Path(sys.base_prefix, "LICENSE.txt"), target / "Python.txt")
    shutil.copyfile(inside / "cdapp" / "assets" / "Archivo-OFL.txt", target / "Archivo, OFL.txt")

    rows = [
        ("Python", python["version"], "PSF-2.0", python["url"], python["sha256"]),
        (
            *("OpenSSL", ssl.OPENSSL_VERSION.split()[1], "Apache-2.0", "with Python"),
            sha256(inside / "libcrypto-3-x64.dll"),
        ),
        (
            *("Microsoft Visual C++ runtime", "14", "Microsoft's, which allows it"),
            *("with Python and Qt", sha256(inside / "VCRUNTIME140.dll")),
        ),
    ]
    pinned = wheels(root)
    for package in PYTHON:
        about = metadata.metadata(package)
        licence = about["License-Expression"] or about["License"] or "ISC"
        wheel = pinned[package]
        rows.append(
            (
                *(about["Name"], about["Version"], licence.split(" which")[0]),
                *(wheel["url"], wheel["hash"].removeprefix("sha256:")),
            )
        )
        for file in metadata.files(package) or []:
            if re.search(r"licen[cs]e|copying", file.name, re.I) and "Commercial" not in file.name:
                shutil.copyfile(file.locate(), target / f"{about['Name']}, {file.stem}.txt")
    for tool, licence in (("cdrdao", "GPL-2.0-or-later"), ("ffmpeg", "LGPL-3.0-or-later")):
        part = parts[tool]
        rows.append((tool, part["version"], licence, part["url"], part["sha256"]))
    for file, (package, licence) in IN_CDRDAO.items():
        made = sha256(app / "tools" / "cdrdao" / file)
        rows.append((file, package, licence, "with cdrdao, from packages.msys2.org", made))
    setup = parts["innosetup"]
    rows.append(("Inno Setup", setup["version"], "its own", setup["url"], setup["sha256"]))

    libraries = []
    for line in (here / "ffmpeg-parts.txt").read_text("utf-8").splitlines():
        if not line.startswith("#"):
            library, repository, revision = line.split()[:3]
            text = target / "ffmpeg" / f"{library}.txt"
            kind = licence_of(text.read_text("utf-8")) if text.exists() else "MISSING"
            libraries.append((library, revision, kind or "see its text", repository))
    said = "\n".join(
        [
            TOP.format(name=name, version=version),
            table(("Part", "Version", "Licence", "From", "SHA-256"), rows),
            "## Inside ffmpeg\n",
            "Each one at the revision that was built. A text can hold more than one licence.\n",
            table(("Library", "Revision", "Licences in its text", "Source"), libraries),
        ]
    )
    (target / "CONTENTS.md").write_text(said, encoding="utf-8", newline="\n")
    missing = [library for library, _, kind, _ in libraries if kind == "MISSING"]
    if missing:
        raise SystemExit(f"run sources.py: without a licence text, {', '.join(missing)}")
