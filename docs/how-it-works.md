# How Handburned works

Choose a folder of music, press Burn, and get a music CD. Windows, English and Spanish.

The program's name is in `src/cdapp/brand.py` and nowhere else in the code. The logo is in `brand/logo`.

## Open it

| File | What it does |
| --- | --- |
| `open-burner.cmd` | The real burner. Pressing Burn writes on the disc in the drive. |
| `open-prototype.cmd` | A simulated burner that never touches a drive. The dark strip offers samples and lets you choose what goes wrong. |

The first time they need [uv](https://docs.astral.sh/uv/) to install Python and Qt. The programs
that do the work, `ffmpeg`, `ffprobe` and `cdrdao`, can be on the PATH, in `.tools/`, or in the
folder named by `CDAPP_TOOLS`. The installed program looks only at the ones it brought, see
[install.md](install.md).

To see what the program finds in the burner, without writing or opening anything:

```powershell
uv run --locked python scripts/look.py
```

## Before Burn

One line at the bottom of the window follows the burner and its disc as they are connected: "ASUS
ready. Put in a blank CD", then "Blank CD, 80 minutes". If there is no burner it says what to check,
and tells apart a burner that Windows does not see from one that it sees with a problem.

It only looks. Windows is asked every two seconds which drives there are, and every five while a
disc is in. cdrdao reads each new disc once. Nothing opens the tray, and nothing is asked while a
burn goes on.

## What happens after Burn

1. Find the burner. With more than one, the person chooses.
2. Wait for a disc and check it: a blank CD-R, not rewritable, with enough room.
3. Ask for a yes if the burner has no protection against interruptions.
4. Prepare the music as one continuous recording, and let cdrdao read all of it once.
5. Look at the disc again. If it is not the same one, stop.
6. Burn once. A burn that fails is never repeated on its own.
7. Read where each song begins and compare it with what was sent. Then open the tray.

Nothing is written before step 6, and until then Cancel costs nothing.

Each burn leaves a record in `%LOCALAPPDATA%\Handburned\records`, with the technical details and all
that cdrdao said. cdrdao writes there by itself, so the record goes on if the window closes. The last
ten are kept.

## What happens to the sound

- Lossless files at 16 bits and 44.1 kHz reach the disc sample by sample. A test compares them.
- Higher resolutions are converted once, with a good resampler and dither.
- MP3 and other lossy files are decoded once. Only peaks above full scale are held back.
- A damaged song, one that lost its end, or one that goes on far past the length it says, stops the
  job before the laser.
- Only files that hold their own sound are opened, whatever their name says. A playlist is not a song.
- A program that does nothing for a minute is ended. A slow disc or USB stick may take longer, as long
  as it keeps reading.
- Loudness is never changed, and no silence is added between songs.

To prove it with a finished disc, put it in the drive and give the folder it came from:

```powershell
uv run --locked python scripts/compare_disc.py "C:/Music/Some album"
```

It only reads, and it can write its results for a figure. [exact.md](exact.md) says what it proves.

## What happens to the names

The names of the disc and of its songs are written on the CD, for players that show them. A CD holds
Latin letters. A name in another alphabet keeps its place in the list, and a field below it says how
it will be written on the CD, as it sounds. Anybody can correct it there. One line above Burn tells
how many names change, so nobody finds out afterwards. The reasons are in [names.md](names.md).

To read the names of a finished disc and compare them with the ones that were asked for:

```powershell
uv run --locked python scripts/read_names.py
```

## Why Python and Qt

1. The burning code already existed in Python, so it could be reused and not rewritten.
2. Qt draws the window itself, without a web browser inside, and speaks to Windows screen readers.
3. Python and Qt go inside the installer, so nobody has to install anything else.

## Work on it

```powershell
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked python scripts/pictures.py
```

The tests and the pictures never open a window, and the tests cannot reach a real drive.

| File | What it holds |
| --- | --- |
| `disc.py` | What goes on the disc. A later mixtape only has to fill the same `Disc`. |
| `folder.py`, `names.py` | Read a folder into a `Disc`, with clean names even without tags |
| `audio.py` | Turns the songs into one recording and its layout |
| `cdtext.py`, `latin.py`, `readback.py` | The names that go on the CD, how other scripts sound, and reading them back |
| `exact.py` | Reads a finished disc and compares it with the songs |
| `engine.py` | The whole job, with no window code |
| `cdrdao.py`, `hardware.py`, `programs.py` | What cdrdao says, what Windows says, and how programs are run |
| `record.py` | The record of each burn |
| `watch.py`, `plugged.py` | Notice the burner and the disc before burning, and what Windows knows of them |
| `burning.py` | What a burner tells the window |
| `burner.py`, `simulator.py` | The real burner and the simulated one |
| `pace.py` | How much of the disc to show as burned |
| `window.py`, `disc_view.py`, `songs.py`, `details.py`, `controls.py` | What is on the screen |
| `strip.py`, `samples.py` | Only for the simulated burner |
| `theme.py` | Colours and type, and what Windows says about both |
| `words.py` | Every sentence, in both languages |
| `start.py`, `check.py` | Only for the installed program: how it opens, and trying it without the laser |
| `installer/` | Makes the installer, checks it and gathers the source code to offer |

## Licence

GPL-3.0-or-later, see [LICENSE](../LICENSE). For the programs it ships with, see [licences.md](licences.md).
