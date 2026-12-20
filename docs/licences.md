# Licences of what the installer contains

This is a reading of each project's own files, not legal advice.

The whole list is made with each build: `licences\CONTENTS.md`, inside the installed program. It has
the version, licence, origin and checksum of each part, and the licence texts are beside it. What is
pinned is in `uv.lock`, `installer/parts.toml` and `installer/ffmpeg-parts.txt`.

| Part | Licence | Fits GPL-3.0 |
| --- | --- | --- |
| cdrdao 1.2.6, the Windows package of its own project | GPL-2.0 or later, in the headers of `dao/main.cc` and `dao/ScsiIf-nt.cc` | Yes |
| The four libraries beside it, from MSYS2 | LGPL-3.0 or later with the Cygwin exception; GPL-3.0 or later with the GCC exception, twice; LGPL-2.1 or later | Yes |
| ffmpeg 9.1, the `lgpl-shared` build of BtbN, with about 100 libraries | LGPL-3.0 or later. Most of the libraries are BSD, MIT or Apache-2.0, and some LGPL or MPL | Yes |
| Qt and PySide6 | LGPL-3.0, or GPL | Yes |
| Python, in the build that `uv` installs, with OpenSSL and a few small libraries | PSF, Apache-2.0, and others like MIT and BSD, in `licences\python` | Yes |
| pykakasi | GPL-3.0-or-later | Yes |
| anyascii, jaconv, deprecated, wrapt | ISC, MIT, MIT and BSD-2-Clause | Yes |
| Archivo, the typeface | SIL Open Font License 1.1 | Yes |
| The start of the program, from PyInstaller | GPL-2.0 or later, with an exception for what it packs | Yes |
| The setup program, from Inno Setup | Its own, which asks for nothing here | It is not part of the program |
| The Visual C++ runtime, from Python and Qt | Microsoft's, which allows shipping it | A system library for the GPL |

cdrdao and ffmpeg run as separate programs. The libraries beside cdrdao were recognised by their
checksums: each one is equal to the file in the MSYS2 package that the list names.

## The source code that has to be offered

Whoever gives somebody the installer also has to give, or offer in the same place, the source of
exactly these versions:

| For | Source |
| --- | --- |
| Handburned | This repository, at the commit of the installer |
| cdrdao | `cdrdao-1.2.6.tar.bz2` of its project |
| `msys-2.0.dll`, the two of GCC and `msys-iconv-2.dll` | The source packages of MSYS2: `msys2-runtime-3.6.5-1`, `gcc-15.2.0-1` and `libiconv-1.18-1` |
| ffmpeg | ffmpeg at `7b14643730`, the scripts that built it at `0b392d4`, and the libraries inside it, each at its revision |
| Qt, PySide6 and pykakasi | The source archives of those versions |

`installer/sources.py` gathers them in `dist/sources`, and the build packs them in
`Handburned-<version>-sources.tar`. Put that file next to the installer, in the same download or on
the same USB stick. That is the simplest way to meet the licences.

## Why this ffmpeg

It had to be a known build, pinned by checksum, with the soxr resampler that the engine uses.

| Build | Why not, or why |
| --- | --- |
| Gyan, essentials | No soxr |
| acoustid, audio only, 7 MB | No soxr and none of the filters |
| Gyan, full, the one used until now | Two programs of 164 MB, and more GPL parts whose source we would owe |
| BtbN, `lgpl-shared` | Has soxr, shares its libraries between both programs, and its scripts name the exact revision of every part |

It still is two thirds of the installed size, for a program that only needs audio. A build of our own
with ffmpeg and soxr alone would take a few megabytes and need two source archives instead of 100.

## For a disc of MP3 files, later

A data disc needs an ISO 9660 image, and cdrdao can write one as a data track. These can make it:

| Option | Licence | Fits GPL-3.0 |
| --- | --- | --- |
| The image maker inside Windows (IMAPI2FS) | Part of Windows, nothing to ship | Yes |
| pycdlib 1.23.0 | LGPL-2.1-only. Its section 3 lets a copy be taken under a later GPL | Yes |
| xorriso | GPL-3.0 or later | Yes, as a separate program |
