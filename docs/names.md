# Names on the CD

A CD can hold names for players that show them (CD-Text). This is what the program writes, and why
some names need another one.

## What is written

- One block in ISO-8859-1, which covers Spanish and the other languages of Western Europe.
- Accents that it lacks are dropped (`Đức` becomes `Duc`). Curved quotes and long dashes become
  plain ones.
- A name in another script is written as it sounds, if that can be told. The person can change it in
  a field below the name. The list in the window keeps the original.
- Anything else becomes `Track 1`, until somebody writes a name. A question mark is never written
  unless the name has one.

- A CD has room for about 3,000 letters, with all the titles and artists together. When they do not
  fit, only the longest names are cut, all at the same length, and end in `...`. No name passes 159
  letters. The list in the window keeps them whole.
- In a disc of many artists, a song that does not say its artist gets `Unknown artist`.

When a name is changed, missing or cut, one line above the Burn button says how many and why, with a
button that goes to them.

## How a name in another script is read

| Script | Read by | Notes |
| --- | --- | --- |
| Japanese | pykakasi 2.3.0, 11 MB installed | Kanji alone could be Chinese, so it is only read if there are kana in some name of the disc |
| Cyrillic, Greek, Korean, Armenian, Georgian | anyascii 0.3.3, under 1 MB | |
| Chinese, Arabic, Hebrew, Thai, Hindi and others | Nobody | They leave vowels out or need a dictionary of their own, so nothing is guessed |

A reading is a guess. Four Japanese readers were tried with 44 titles of songs (2026-12-19), counting
only the readings that are the usual ones:

| Reader | Right | Installed |
| --- | --- | --- |
| cutlet 0.5.2 with unidic-lite | 37 | 251 MB |
| SudachiPy 0.7.0, small dictionary | 37 | 114 MB |
| janome 0.5.3 | 36 | 113 MB or more |
| pykakasi 2.3.0 | 35 | 11 MB |

The mistakes are alike: joined words (`gishi` read as `kishi`) and poetic readings. Ten times the
size does not avoid them, so the smallest is used and the person is told that it may be wrong.

## Why Japanese is not written

The standard has a Japanese block (MS-JIS) that can go beside the Latin one, and the layout file of
cdrdao accepts it. But version 1.2.6, the one used here, does not write it as the standard asks:

| The standard asks | cdrdao 1.2.6, `dao/CdTextEncoder.cc` |
| --- | --- |
| Bit 7 of the fourth byte of every pack says "two bytes per character" | Nothing ever sets it. `CdTextPackEntry` starts at zero and only writes the block and the position |
| Two zero bytes end each text | One zero byte (`CdTextItem::setRawText`, `Util::from_utf8`) |
| The position counts characters | It counts bytes |

A player could take such a block for Latin text or reject it, so it is not written. The rules come
from libburn's `doc/cdtext.txt`, which describes MMC-3 and the Sony documents.

Two more things in cdrdao shape what is written. A song without a title would get the title of the
disc, and a disc where only some songs have an artist is refused. So every song gets a title, and
either all have an artist or none does.

## Check a finished disc

```powershell
uv run --locked python scripts/read_names.py
```

It reads the names from the disc in the burner and compares them with the record of the last burn.
It writes nothing. Not every drive can read names back, and the script says so.
