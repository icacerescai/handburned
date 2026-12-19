# Is the disc the same as the files?

`scripts/compare_disc.py` answers this with a finished disc. Anybody can repeat it with their own.

```powershell
uv run --locked python scripts/compare_disc.py "C:/Music/Some album" --json result.json
```

If songs were left out or moved before the burn, add `--songs 1,2,5,4`: the numbers of the songs in
the folder, in the order of the disc. A whole CD takes a few minutes and up to 2 GB of temporary
files, more with high resolution music. They are deleted at the end.

## What it does

1. Prepares the songs of the folder again, with the same code as a burn.
2. Checks that the songs on the disc begin where they should.
3. Reads all the sound of the disc. A sector that fails is read again, up to five times.
4. Finds the offset, and compares every sample.

It only reads. Nothing is written on the disc, the tray stays closed and the folder is not touched.

## What it covers

| File | What the disc is compared with |
| --- | --- |
| Lossless, 16 bit and 44.1 kHz, stereo | The samples in the file |
| The same, with one channel | The samples in the file, the same ones on both sides |
| Lossless with another resolution or rate | The prepared master. The file was converted before the burn |
| Lossy, such as MP3, at any rate | The prepared master. The file was decoded before the burn |

So only the first two are exact copies of the file. The output says which songs are of each kind.

A CD is divided into frames of 588 samples. If the last song does not fill its last frame, the rest
is silence, and those samples are counted too.

Converted and decoded songs give the same master again only with the same version of ffmpeg.

It compares numbers. It says nothing about how a player or a room sounds.

## What it prints

One line for each song, and no names.

- **Compared**: how many samples. One sample is a pair, left and right, so there are 44,100 in a
  second.
- **Different**: how many of those are not the same on the disc.
- **Read again**: sectors that did not come at the first try. They are read in groups of 26, and when
  a group fails all of it is read again. A sector that never comes is told apart, and then the script
  does not say that the disc is equal.
- **Offset**: how many samples later the music is on the disc. Most drives move it a little when
  writing and when reading, always by the same amount. This is the sum of both, so 0 does not mean
  that each one is 0. It is one number for the whole disc. If it is not 0, that many samples at one
  end of the disc are out of reach, and the output says so.

It ends with 0 if all is equal, 1 if something is different or unreadable, and 2 if there was nothing
to compare.

## The file for the figure

`--json` writes the same numbers, and one millisecond of sound: 44 samples from before the burn and
the same 44 read from the disc, left and right. `compared_with` says if the first ones are those of
the file or of the prepared master. They come from the loudest place near the middle of the longest
song, and a copied song is preferred. There is no other music in it, and no names.
