# Code signing policy

> **Status: pending approval.** Handburned has applied for free code signing through SignPath Foundation. Code signing is not active yet; until approval is granted and a signed release is published, the Windows installer remains unsigned.

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

## Roles

- **Authors:** Isa ([@icacerescai](https://github.com/icacerescai))
- **Reviewers:** Isa ([@icacerescai](https://github.com/icacerescai)) — every change proposed by outside contributors (such as pull requests) is reviewed before merging, with particular attention to build scripts and CI workflows.
- **Approvers:** Isa ([@icacerescai](https://github.com/icacerescai)) — every release signing request requires manual approval.

## Privacy

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

Handburned is fully offline. It makes no network requests, collects no telemetry, and does not check for updates (`PySide6.QtNetwork` and Qt network plugins are excluded from the packaged build). None of the bundled third-party components (`cdrdao`, `ffmpeg`, `ffprobe`, Python, Qt/PySide6, `pykakasi`, `anyascii`) contact any network service when run by Handburned.

## What is signed and what is not

Once code signing is active, all signed binaries are built automatically from this repository on GitHub-hosted `windows-latest` runners via [`.github/workflows/installer.yml`](../.github/workflows/installer.yml):

- **Signed:** only Handburned's own binaries built from this repository:
  - `Handburned.exe`
  - `Handburned-<version>-setup.exe`
- **Not signed:** third-party open-source binaries and libraries bundled in the installer (`cdrdao.exe`, `ffmpeg.exe`, `ffprobe.exe`, MSYS2 DLLs, FFmpeg DLLs, Python, OpenSSL, Qt/PySide6, and the Visual C++ runtime) are **never** signed with the project's certificate. They are distributed unmodified from their upstream releases, pinned by SHA-256 checksum in [`installer/parts.toml`](../installer/parts.toml) and [`uv.lock`](../uv.lock), and documented in [docs/licences.md](licences.md).
