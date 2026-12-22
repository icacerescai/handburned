# Code signing policy

The Windows installer is unsigned, so Windows may show a warning when it is opened. The project may apply again for code signing through [SignPath Foundation](https://signpath.org) later.

## Privacy

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

Handburned is fully offline. It makes no network requests, collects no telemetry, and does not check for updates (`PySide6.QtNetwork` and Qt network plugins are excluded from the packaged build). None of the bundled third-party components (`cdrdao`, `ffmpeg`, `ffprobe`, Python, Qt/PySide6, `pykakasi`, `anyascii`) contact any network service when run by Handburned.

## Build and signing

The installer is built from this repository on GitHub-hosted `windows-latest` runners via [`.github/workflows/installer.yml`](../.github/workflows/installer.yml). The workflow includes signing steps that are inactive without credentials.

Third-party binaries and libraries bundled in the installer (`cdrdao.exe`, `ffmpeg.exe`, `ffprobe.exe`, MSYS2 DLLs, FFmpeg DLLs, Python, OpenSSL, Qt/PySide6, and the Visual C++ runtime) are distributed unmodified from their upstream releases, pinned by SHA-256 checksum in [`installer/parts.toml`](../installer/parts.toml) and [`uv.lock`](../uv.lock), and documented in [docs/licences.md](licences.md).
