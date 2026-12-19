# Licences of what the installer will contain

Read on 2026-12-19 from the source of each project. This is a reading, not legal advice.

| Part | Licence | Fits GPL-3.0 | What shipping it asks for |
| --- | --- | --- | --- |
| cdrdao 1.2.6 | GPL-2.0 or later, in the headers of `dao/main.cc` and `dao/ScsiIf-nt.cc` | Yes | Its licence, and the source of the exact version next to the download |
| ffmpeg | LGPL-2.1 or later. Building with `--enable-gpl` makes it GPL-2.0 or later, and `--enable-version3` raises it to version 3 | Yes | Its licence, the source of the exact version and the build options |
| Qt and PySide6 | LGPL-3.0, or GPL | Yes | Its licence and the source, or an offer of it |
| Python | PSF licence | Yes | Its licence |
| pykakasi | GPL-3.0-or-later | Yes | Its licence and the source |
| anyascii | ISC | Yes | Its licence |
| jaconv, deprecated and wrapt, used by pykakasi | MIT, MIT and BSD-2-Clause | Yes | Their licences |
| Archivo, the typeface | SIL Open Font License 1.1 | Yes | Its licence, already in `src/cdapp/assets` |

cdrdao and ffmpeg run as separate programs. They may travel in the same installer.

## Before the first public installer

- The Windows package of cdrdao also contains the MSYS2 runtime and the GCC and iconv libraries.
  Each has its own licence and source. They still have to be listed one by one.
- The ffmpeg used by the old engine is a full build: 164 MB for `ffmpeg.exe` and as much again for
  `ffprobe.exe`. This program needs only audio decoding and resampling with libsoxr. A small build
  of our own would be lighter, and its source and options would be ours to publish.
- Put the source archives in the same release as the installer. That is the simplest way to meet
  the GPL's source condition.

## For a disc of MP3 files, later

A data disc needs an ISO 9660 image, and cdrdao can write one as a data track. These can make it:

| Option | Licence | Fits GPL-3.0 |
| --- | --- | --- |
| The image maker inside Windows (IMAPI2FS) | Part of Windows, nothing to ship | Yes |
| pycdlib 1.23.0 | LGPL-2.1-only. Its section 3 lets a copy be taken under a later GPL | Yes |
| xorriso | GPL-3.0 or later | Yes, as a separate program |
