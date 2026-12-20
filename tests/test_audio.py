"""What reaches the disc, compared sample by sample with what the files hold."""

import math
import re
import subprocess
import wave
from array import array

import pytest
from test_folder import needs_tools

from cdapp import audio
from cdapp.disc import Source
from cdapp.folder import read_folder
from cdapp.programs import ProgramFailed, Runner, find

pytestmark = needs_tools


def tone(seconds, rate=44100, channels=2, level=0.5, pitch=441.7, start=0):
    """A steady tone. `start` continues it, so that a cut between two songs can be heard."""
    samples = array("h")
    for n in range(start, start + round(seconds * rate)):
        left = round(32767 * level * math.sin(2 * math.pi * pitch * n / rate))
        right = round(32767 * level * math.sin(2 * math.pi * 1.5 * pitch * n / rate))
        samples.extend([left, right][:channels])
    return samples


def write(path, samples, rate=44100, channels=2):
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, 2, rate, 0, "NONE", ""))
        out.writeframes(samples.tobytes())
    return path


def ffmpeg(*arguments):
    command = [find("ffmpeg"), "-v", "error", "-y", *map(str, arguments)]
    subprocess.run(command, check=True)


def burned(disc, work, **options):
    """The master made from a disc, as samples, with its layout."""
    work.mkdir()
    lines = []
    made = audio.prepare(
        disc, find("ffmpeg"), Runner(work), lambda song: None, lines.append, **options
    )
    with wave.open(str(work / "master.wav")) as master:
        assert master.getparams()[:3] == (2, 2, 44100)
        samples = array("h", master.readframes(master.getnframes()))
    assert len(samples) == made.frames * audio.FRAME * 2
    return made, samples, lines


@pytest.mark.parametrize(
    "form",
    [["-c:a", "pcm_s16le", "a.wav"], ["a.flac"], ["-c:a", "alac", "a.m4a"], ["a.aiff"]],
    ids=["wav", "flac", "alac", "aiff"],
)
def test_lossless_cd_files_are_copied_bit_for_bit(tmp_path, form):
    first, second = tone(5.013), tone(4.5, pitch=997, level=1.0)
    music = tmp_path / "music"
    music.mkdir()
    for name, samples in (("1", first), ("2", second)):
        source = write(tmp_path / f"{name}.wav", samples)
        ffmpeg("-i", source, *form[:-1], music / (name + form[-1]))
    disc = read_folder(music)
    assert all(track.source.exact for track in disc.tracks)
    made, samples, _ = burned(disc, tmp_path / "work")
    whole = first + second
    assert samples[: len(whole)] == whole  # every sample, with nothing between the songs
    assert not any(samples[len(whole) :])
    assert len(samples) - len(whole) < audio.FRAME * 2
    assert made.starts == [0, len(first) // 2 // audio.FRAME]


def test_a_mono_lossless_file_goes_untouched_to_both_sides(tmp_path):
    samples = tone(4.2, channels=1)
    music = tmp_path / "music"
    music.mkdir()
    write(music / "1.wav", samples, channels=1)
    _, made, _ = burned(read_folder(music), tmp_path / "work")
    assert made[0::2][: len(samples)] == samples
    assert made[1::2][: len(samples)] == samples


def loudness(samples):
    return 10 * math.log10(sum(s * s for s in samples) / len(samples) / 32768**2)


def test_higher_resolution_is_converted_once_with_dither(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    pitch = "aevalsrc=0.25*sin(2*PI*1000*t)|0.25*sin(2*PI*1500*t):s=96000:d=5"
    ffmpeg("-f", "lavfi", "-i", pitch, "-c:a", "pcm_s24le", music / "1.wav")
    ffmpeg("-f", "lavfi", "-i", pitch, "-c:a", "pcm_s24le", music / "2.wav")
    disc = read_folder(music)
    assert disc.tracks[0].source == Source("pcm_s24le", 96000, 2, 24)
    made, samples, _ = burned(disc, tmp_path / "work")
    assert made.frames == 750
    assert made.starts == [0, 375]
    left = samples[0::2][44100 : 44100 * 4]
    ideal = [0.25 * 32768 * math.sin(2 * math.pi * 1000 * n / 44100) for n in range(44100 * 3)]
    errors = [a - b for a, b in zip(left, ideal, strict=True)]
    noise = math.sqrt(sum(e * e for e in errors) / len(errors))
    assert 0.4 < noise < 0.8  # two flat dice make 0.5 of a step; without dither it would be 0.29
    assert abs(sum(errors) / len(errors)) < 0.02


def test_a_quiet_sound_below_one_step_survives_because_of_dither(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    quiet = "aevalsrc=0.4/32768*sin(2*PI*1000*t)|0:s=96000:d=5"
    ffmpeg("-f", "lavfi", "-i", quiet, "-c:a", "pcm_s24le", music / "1.wav")
    _, samples, _ = burned(read_folder(music), tmp_path / "work")
    left = samples[0::2][:220500]
    found = (
        2
        / len(left)
        * sum(s * math.sin(2 * math.pi * 1000 * n / 44100) for n, s in enumerate(left))
    )
    assert found == pytest.approx(0.4, abs=0.05)


def decoded(music):
    ffmpeg("-i", music / "1.mp3", "-f", "f32le", music.parent / "plain.raw")
    return array("f", (music.parent / "plain.raw").read_bytes())


def test_a_loud_mp3_is_not_clipped_and_keeps_its_loudness(tmp_path):
    """A square wave at full scale comes out of an MP3 with peaks far above it."""
    music = tmp_path / "music"
    music.mkdir()
    square = array("h", [32000 if n // 100 % 2 else -32000 for n in range(44100 * 5) for _ in "12"])
    source = write(tmp_path / "loud.wav", square)
    ffmpeg("-i", source, "-b:a", "128k", music / "1.mp3")
    _, samples, lines = burned(read_folder(music), tmp_path / "work")
    assert any("held back" in line for line in lines)
    flat = sum(abs(s) >= 32767 for s in samples)
    assert flat == 0
    plain = decoded(music)
    assert max(map(abs, plain)) > 1.05
    assert loudness(samples) == pytest.approx(loudness([s * 32768 for s in plain]), abs=1.5)


def test_an_ordinary_mp3_is_only_decoded(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    source = write(tmp_path / "calm.wav", tone(5, level=0.3))
    ffmpeg("-i", source, "-b:a", "192k", music / "1.mp3")
    _, samples, lines = burned(read_folder(music), tmp_path / "work")
    assert lines == []  # nothing was held back
    # Every sample is the decoded one, rounded with dither: at most two steps away.
    assert all(abs(a - b * 32768) < 2.1 for a, b in zip(samples, decoded(music), strict=False))


@pytest.mark.parametrize(
    ("rate", "codec", "name"),
    [(44100, "libmp3lame", "mp3"), (48000, "libmp3lame", "mp3"), (96000, "pcm_s24le", "wav")],
)
def test_one_album_in_two_files_plays_without_a_gap(tmp_path, rate, codec, name):
    music = tmp_path / "music"
    music.mkdir()
    half = round(5.01 * rate)
    for number in (0, 1):
        part = tone(5.01, rate=rate, level=0.4, start=number * half)
        source = write(tmp_path / f"{number}.wav", part, rate=rate)
        ffmpeg("-i", source, "-c:a", codec, "-b:a", "320k", music / f"{number + 1}.{name}")
    _, samples, _ = burned(read_folder(music), tmp_path / "work")
    left = samples[0::2]
    assert len(left) == pytest.approx(2 * 5.01 * 44100, abs=audio.FRAME + 1)
    ideal = tone(10.02, level=0.4)[0::2]
    joint = round(5.01 * 44100)
    errors = [abs(left[n] - ideal[n]) for n in range(joint - 2000, joint + 2000)]
    # An MP3 differs a little everywhere. A gap would differ by the whole tone, about 13000.
    assert max(errors) < (700 if name == "mp3" else 4)


def test_a_mixed_folder_copies_what_it_can(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    exact = tone(4.3)
    ffmpeg("-i", write(tmp_path / "a.wav", tone(4.1)), "-b:a", "192k", music / "1.mp3")
    write(music / "2.wav", exact)
    ffmpeg("-i", write(tmp_path / "b.wav", tone(4.1)), "-ar", "48000", music / "3.flac")
    made, samples, _ = burned(read_folder(music), tmp_path / "work")
    assert len(made.starts) == 3
    start = round(4.1 * 44100) * 2
    assert samples[start : start + len(exact)] == exact


def test_a_damaged_lossless_file_stops_before_the_disc(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    ffmpeg("-i", write(tmp_path / "a.wav", tone(5)), music / "1.flac")
    data = bytearray((music / "1.flac").read_bytes())
    data[len(data) // 2 : len(data) // 2 + 400] = bytes(400)
    (music / "1.flac").write_bytes(data)
    disc = read_folder(music)
    with pytest.raises(audio.BadSong):
        burned(disc, tmp_path / "work")


def test_a_recorded_stream_is_whole_and_a_cut_file_is_not(tmp_path):
    """Both have less sound than the file announces. A stream announces the most there can be."""
    music = tmp_path / "music"
    music.mkdir()
    whole = write(tmp_path / "a.wav", tone(4.321)).read_bytes()
    at = whole.index(b"data") + 4
    (music / "1.wav").write_bytes(whole[:at] + b"\xff" * 4 + whole[at + 4 :])
    disc = read_folder(music)
    _, sound, _ = burned(disc, tmp_path / "work")
    assert sound.tobytes().startswith(whole[at + 4 :])
    (music / "1.wav").write_bytes(whole[: len(whole) * 97 // 100])
    with pytest.raises(audio.BadSong):
        burned(read_folder(music), tmp_path / "again")


def test_a_song_cut_short_is_not_burned_as_if_it_were_whole(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    write(music / "1.wav", tone(4))
    disc = read_folder(music)
    disc.tracks[0].seconds = 60
    with pytest.raises(audio.BadSong):
        burned(disc, tmp_path / "work")


@pytest.mark.parametrize("share", [0.5, 0.96])
def test_an_mp3_without_its_end_is_not_burned(tmp_path, share):
    music = tmp_path / "music"
    music.mkdir()
    song = music / "1.mp3"
    ffmpeg("-i", write(tmp_path / "a.wav", tone(30)), "-b:a", "128k", song)
    burned(read_folder(music), tmp_path / "whole")
    song.write_bytes(song.read_bytes()[: int(song.stat().st_size * share)])
    with pytest.raises(audio.BadSong):
        burned(read_folder(music), tmp_path / "cut")


def announce(song, seconds):
    """Change the length that a FLAC says it has. The music stays."""
    data = bytearray(song.read_bytes())
    data[18:26] = (int.from_bytes(data[18:26]) >> 36 << 36 | seconds * 44100).to_bytes(8)
    song.write_bytes(data)


def test_a_song_far_longer_than_it_says_is_stopped(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    quiet = "anullsrc=r=44100:cl=stereo"
    ffmpeg("-f", "lavfi", "-i", quiet, "-t", 600, "-c:a", "flac", music / "1.flac")
    announce(music / "1.flac", 5)
    disc = read_folder(music)
    assert disc.seconds == 5
    with pytest.raises(audio.BadSong) as error:
        burned(disc, tmp_path / "work")
    assert "1.flac" in str(error.value)


def test_a_song_a_little_longer_than_it_says_is_whole(tmp_path):
    music = tmp_path / "music"
    music.mkdir()
    samples = tone(7)
    ffmpeg("-i", write(tmp_path / "a.wav", samples), music / "1.flac")
    announce(music / "1.flac", 5)
    _, sound, _ = burned(read_folder(music), tmp_path / "work")
    assert sound[: len(samples)] == samples


def test_a_song_changed_for_a_playlist_is_not_prepared(tmp_path):
    """Between reading the folder and Burn there is time to change a file."""
    music = tmp_path / "music"
    music.mkdir()
    write(music / "1.wav", tone(5))
    disc = read_folder(music)
    (music / "1.wav").rename(music / "private.dat")
    (music / "1.wav").write_text("ffconcat version 1.0\nfile private.dat\n")
    with pytest.raises(audio.BadSong):
        burned(disc, tmp_path / "work")


# The layout


CDRDAO = find("cdrdao")


@pytest.mark.skipif(not CDRDAO, reason="needs cdrdao")
def test_the_real_cdrdao_understands_the_layout(tmp_path):
    """`show-toc` and `read-test` only read the files. They never open a drive."""
    music = tmp_path / "music"
    music.mkdir()
    write(music / "1.wav", tone(4.505))
    write(music / "2.wav", tone(4.2))
    disc = read_folder(music)
    disc.title, disc.tracks[0].title = 'Say "\\101"', "Ñandú"
    made, _, _ = burned(disc, tmp_path / "work")
    runner = Runner(tmp_path / "work")
    shown = runner.run([CDRDAO, "show-toc", made.layout])
    assert re.findall(r"START\s+(\S+?)\(", shown) == [audio.msf(at) for at in made.starts]
    assert re.findall(r"END\s+(\S+?)\(", shown)[-1] == audio.msf(made.frames)
    runner.run([CDRDAO, "read-test", made.layout])
    (tmp_path / "work" / "master.wav").write_bytes(b"")
    with pytest.raises(ProgramFailed):
        runner.run([CDRDAO, "read-test", made.layout])
