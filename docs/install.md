# The installer

One file, `Handburned-<version>-setup.exe`. It needs Windows 10 (1809) or 11, 64 bits. It brings all
the program needs and downloads nothing. It installs for the person who opens it, without an
administrator, in `%LOCALAPPDATA%\Programs\Handburned`, with an entry in the Start menu. No drivers
and no firmware are installed. Burning does not need an administrator either.

## What Windows will say

It is not signed, so send these two lines with it.

> **English.** Windows will say "Windows protected your PC". Press "More info" and then "Run anyway".
>
> **Español.** Windows va a decir "Windows protegió su PC". Apretá "Más información" y después
> "Ejecutar de todas formas" (en algunos PC dice "de todos modos").

On some Windows 11 PCs, Smart App Control is on. It blocks programs without a signature and has no
button to go on, so this installer cannot be used there. Only a signed one could.

The project may apply again for code signing through [SignPath Foundation](https://signpath.org)
later; see the [Code signing policy](code-signing-policy.md).

The whole explanation for the person who installs it, in Spanish, is in
`docs/para-quien-lo-instala.txt`.

## Updating and removing

- A newer installer goes over the older one. It leaves nothing of the old program, and the records
  of the burns stay.
- Setup and the uninstaller do not touch the program while it is open or while cdrdao is still
  finishing a disc. They ask to close it or to wait.
- Uninstalling asks whether to delete the records too. The answer is no unless the person says yes.
- The uninstaller cannot delete itself while it runs. It leaves a copy of 4 MB in the temporary
  folder, marked as done, and the next uninstaller made with Inno Setup removes it.
- If the program cannot open, it says so in one sentence, and where the file with the reason is.

## Build it

```powershell
uv run --locked --python 3.13.18 --group installer python installer/build.py
```

The Python that runs it goes inside, so it has to be the one that `installer/parts.toml` names. `uv`
brings it, if `uv` itself is recent.

It leaves the installer in `dist`. The first time it downloads cdrdao, ffmpeg and Inno Setup, pinned
by checksum in the same file. It stops if PyInstaller left out a module that this Python has.
`--quick` makes a larger file in less time, to try things.

## Check it

```powershell
uv run --locked --group installer python installer/check.py
```

It installs the real `.exe` in a home of its own, with spaces and accents in its path and an empty
PATH, and goes through all this:

- the four kinds of music up to the step before the laser, with the real cdrdao, and the burner if
  there is one;
- a folder chosen in the window, and a whole simulated burn of it;
- how long the program takes to be usable, with the opening and skipping it;
- a search in every file for the names, folders and burned music of the PC that built it;
- a copy that lost a file, an update over an older version, and the uninstaller.

If Handburned is installed on this PC, the check leaves it alone. It packs the same files once more
under another identity, so Windows takes them for another program, and goes through all this with
that installer.

Its windows open on a desktop that nobody sees. It never writes on a disc. `--without-burner` does not
even ask which drives there are, for when one is busy.

The installed program can be tried on any PC in the same way, without a window:

```powershell
& "$env:LOCALAPPDATA\Programs\Handburned\Handburned.exe" --check C:\folder\of\music C:\folder\of\result
```

It leaves `report.json` and the recording that would be burned. `--simulated` before `--check` leaves
the drives alone.

## Offer it

The build also leaves `Handburned-<version>-sources.tar`. Put it next to the installer, see
`docs/licences.md`. It packs the folder `dist/sources`, which this fills the first time:

```powershell
uv run --locked --group installer python installer/sources.py
```
