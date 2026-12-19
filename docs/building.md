# Run Handburned from the source

You need Windows 10 or 11 and [uv](https://docs.astral.sh/uv/), which installs Python and Qt the first time.

Handburned calls three programs: `ffprobe` and `ffmpeg` to read and convert the music, and `cdrdao` to burn. Put them on the PATH, or in a folder named by the variable `CDAPP_TOOLS`.

| To | Open |
| --- | --- |
| try it without a burner | `open-prototype.cmd` |
| burn a real disc | `open-burner.cmd` |

`open-prototype.cmd` never reaches a drive. A dark strip at the bottom offers sample discs and lets you choose what goes wrong.

With `open-burner.cmd`, the Burn button writes on the disc in the drive.

## Work on it

```powershell
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked python scripts/pictures.py
```

The tests and the pictures open no window and reach no burner.

| File | What it holds |
| --- | --- |
| `disc.py` | What goes on the disc |
| `folder.py`, `names.py` | Read a folder into a `Disc`, with clean names |
| `audio.py` | Copies or converts the music |
| `engine.py`, `cdrdao.py`, `hardware.py` | Find the burner, look at the disc and burn it |
| `simulator.py` | The pretend burner |
| `pace.py` | How much of the disc to show as burned |
| `disc_view.py`, `songs.py`, `window.py` | The disc, the list of songs and the window |
| `words.py` | Every sentence, in both languages |
| `start.py`, `check.py` | Only for the installed program: how it opens, and trying it without the laser |
| `installer/` | Makes the installer, checks it and gathers the source code to offer |

## Why Python and Qt

The burning engine began in Python and already had tests. Qt draws the window without a web browser inside, and speaks to the screen readers of Windows. Both go inside the installer, so nobody has to install them. How to make it, check it and send it is in [install.md](install.md).

What the program does, step by step, is in [how-it-works.md](how-it-works.md).
