import json
import shutil
import subprocess
import sys
import time
import tracemalloc
import wave

import pytest

from cdapp import folder as folder_module
from cdapp import programs
from cdapp.folder import FolderError, Trouble, in_order, read_folder

needs_tools = pytest.mark.skipif(
    not (shutil.which("ffprobe") and shutil.which("ffmpeg")), reason="needs ffmpeg and ffprobe"
)


def silence(path, seconds=1):
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, 44100, 0, "NONE", ""))
        out.writeframes(bytes(44100 * 4 * seconds))


def encode(path, seconds=1, **tags):
    source = path.with_suffix(".tmp.wav")
    silence(source, seconds)
    extra = [arg for key, value in tags.items() for arg in ("-metadata", f"{key}={value}")]
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(source), *extra, str(path)]
    subprocess.run(command, check=True)
    source.unlink()


@needs_tools
def test_names_and_lengths_come_from_the_files(tmp_path):
    encode(tmp_path / "b.mp3", 2, title="Ñandú", artist="Ana", album="Río", track="1/2")
    encode(tmp_path / "a.flac", 3, title="Último", artist="Ana", album="Río", track="2/2")
    disc = read_folder(tmp_path)
    assert (disc.title, disc.artist) == ("Río", "Ana")
    assert [track.title for track in disc.tracks] == ["Ñandú", "Último"]
    assert disc.seconds == pytest.approx(5, abs=0.2)


@needs_tools
def test_untagged_files_use_their_names_in_natural_order(tmp_path):
    folder = tmp_path / "Numbers"
    folder.mkdir()
    for name in ("10 Ten.wav", "2 Two.wav", "1 One.wav"):
        silence(folder / name)
    disc = read_folder(folder)
    assert [track.title for track in disc.tracks] == ["One", "Two", "Ten"]
    assert disc.title == "Numbers"


@needs_tools
def test_a_damaged_song_is_named(tmp_path):
    (tmp_path / "broken.mp3").write_bytes(b"not music")
    with pytest.raises(FolderError) as error:
        read_folder(tmp_path)
    assert (error.value.trouble, error.value.name) == (Trouble.UNREADABLE, "broken.mp3")


def test_repeated_track_numbers_fall_back_to_file_names(tmp_path):
    found = [(tmp_path / "b.mp3", {"track": "1"}), (tmp_path / "a.mp3", {"track": "1"})]
    assert [path.name for path, _ in in_order(found)] == ["a.mp3", "b.mp3"]


def test_two_discs_in_one_folder_stay_in_order(tmp_path):
    found = [
        (tmp_path / "x.mp3", {"disc": "2", "track": "1"}),
        (tmp_path / "y.mp3", {"disc": "1/2", "track": "2"}),
        (tmp_path / "z.mp3", {"disc": "1/2", "track": "1"}),
    ]
    assert [path.name for path, _ in in_order(found)] == ["z.mp3", "y.mp3", "x.mp3"]


def test_folders_without_music_say_which_kind(tmp_path):
    with pytest.raises(FolderError) as error:
        read_folder(tmp_path)
    assert error.value.trouble is Trouble.EMPTY
    (tmp_path / "inside").mkdir()
    silence(tmp_path / "inside" / "song.wav")
    with pytest.raises(FolderError) as error:
        read_folder(tmp_path)
    assert error.value.trouble is Trouble.NESTED


@needs_tools
def test_a_real_folder_opens_in_the_window(window, read, tmp_path):
    silence(tmp_path / "01 First.wav", 61)
    silence(tmp_path / "02 Second.wav", 61)
    window.open_folder(tmp_path)
    read(window)
    assert window.headline.text() == "Fits"
    assert window.hint.text() == "2 songs. 2 of 80 minutes."
    assert window.songs.rows[1].title.text() == "Second"


@needs_tools
def test_music_without_tags_gives_a_clean_disc(tmp_path):
    folder = tmp_path / "ana - Río (2003) [MP3]"
    folder.mkdir()
    for name in ("02 - ana - dos_final", "01 - ana - uno"):
        encode(folder / f"{name}.mp3", title="Track 1", artist="Unknown Artist")
    disc = read_folder(folder)
    assert (disc.title, disc.artist) == ("Río", "Ana")
    assert [track.title for track in disc.tracks] == ["Uno", "Dos"]


@needs_tools
def test_a_picture_in_the_folder_takes_no_memory(tmp_path):
    """Nothing shows it, and in a folder from somebody else it can have any size."""
    silence(tmp_path / "1.wav")
    with (tmp_path / "cover.jpg").open("wb") as picture:
        picture.truncate(64 << 20)
    tracemalloc.start()
    try:
        assert len(read_folder(tmp_path).tracks) == 1
        assert tracemalloc.get_traced_memory()[1] < 8 << 20
    finally:
        tracemalloc.stop()


@needs_tools
def test_what_a_mac_leaves_beside_the_songs_is_not_a_song(tmp_path):
    silence(tmp_path / "One.wav")
    (tmp_path / "._One.wav").write_bytes(bytes.fromhex("0005160700020000") + bytes(4088))
    assert [track.title for track in read_folder(tmp_path).tracks] == ["One"]


def made_by(source, target, *arguments):
    """What a program that records a stream writes: it cannot go back to say the length."""
    command = ["ffmpeg", "-v", "error", "-i", str(source), *arguments, "-"]
    target.write_bytes(subprocess.run(command, capture_output=True, check=True).stdout)


@needs_tools
@pytest.mark.parametrize("form", ["flac", "wav"])
def test_a_song_that_does_not_say_its_length_is_measured(tmp_path, form):
    source = tmp_path / "source.tmp"
    silence(source, 7)
    made_by(source, tmp_path / f"1.{form}", "-f", form)
    disc = read_folder(tmp_path)
    assert disc.seconds == pytest.approx(7, abs=0.01)
    assert disc.tracks[0].source.exact


@needs_tools
@pytest.mark.parametrize(
    ("name", "options"),
    [
        ("1.mp3", ["-c:a", "libmp3lame", "-q:a", "2", "-write_xing", "0"]),
        ("1.aac", ["-c:a", "aac", "-b:a", "192k", "-f", "adts"]),
    ],
)
def test_the_length_is_not_guessed_from_how_the_song_begins(tmp_path, name, options):
    """Five seconds of silence take little room, and the rest would seem four times longer."""
    quiet_then_loud = "aevalsrc='if(lt(t,5),0,random(0)/4)':s=44100:d=40"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", quiet_then_loud, "-ac", "2"]
    subprocess.run([*command, *options, str(tmp_path / name)], check=True)
    assert read_folder(tmp_path).seconds == pytest.approx(40, abs=0.1)


@needs_tools
def test_a_compilation_is_not_named_after_its_first_song(tmp_path):
    folder = tmp_path / "Para el auto"
    folder.mkdir()
    for number, (track, album) in enumerate((("3", "Río"), ("1", "Mar"), ("2", "Sol")), 1):
        tags = {"title": album, "artist": f"Band {number}", "album_artist": f"Band {number}"}
        encode(folder / f"0{number} {album}.flac", album=album, track=track, **tags)
    disc = read_folder(folder)
    assert (disc.title, disc.artist) == ("Para el auto", "")
    # The numbers belong to three different records. The files are in the order somebody chose.
    assert [track.title for track in disc.tracks] == ["Río", "Mar", "Sol"]


@needs_tools
def test_one_song_without_tags_does_not_change_the_name_of_the_record(tmp_path):
    for name, tags in (("1", {}), ("2", {"album": "Río"}), ("3", {"album": "Río"})):
        encode(tmp_path / f"{name}.flac", **tags)
    assert read_folder(tmp_path).title == "Río"


@needs_tools
def test_the_songs_are_read_several_at_a_time(tmp_path, monkeypatch):
    for number in range(8):
        silence(tmp_path / f"{number}.wav")
    together, most, probe = [], [0], folder_module._probe

    def watched(path, reader):
        together.append(path)
        most[0] = max(most[0], len(together))
        time.sleep(0.05)
        together.remove(path)
        return probe(path, reader)

    monkeypatch.setattr(folder_module, "_probe", watched)
    assert len(read_folder(tmp_path).tracks) == 8
    assert 2 <= most[0] <= 4


@needs_tools
def test_accents_in_the_oldest_tags_are_kept(tmp_path):
    """ID3v1 has 30 bytes for each name and does not say in which alphabet they are."""
    encode(tmp_path / "1.mp3")
    command = ["ffmpeg", "-v", "error", "-i", str(tmp_path / "1.mp3"), "-map_metadata", "-1"]
    command += ["-c", "copy", "-id3v2_version", "0", "-write_id3v1", "0"]
    subprocess.run([*command, str(tmp_path / "2.mp3")], check=True)
    (tmp_path / "1.mp3").unlink()
    names = [name.encode("latin-1").ljust(30, b"\0") for name in ("Canción", "Ñandú", "Río")]
    with (tmp_path / "2.mp3").open("ab") as file:
        file.write(b"TAG" + b"".join(names) + b"2003" + bytes(30) + b"\xff")
    disc = read_folder(tmp_path)
    assert (disc.title, disc.artist, disc.tracks[0].title) == ("Río", "Ñandú", "Canción")


# Files that are not what they seem, and readers that never end


def unreadable(folder):
    """The name that the person is told."""
    with pytest.raises(FolderError) as error:
        read_folder(folder)
    assert error.value.trouble is Trouble.UNREADABLE
    return error.value.name


@needs_tools
def test_a_playlist_with_the_name_of_a_song_brings_no_other_file(tmp_path):
    silence(tmp_path / "private.dat", 5)
    (tmp_path / "1.mp3").write_text("ffconcat version 1.0\nfile private.dat\n")
    assert unreadable(tmp_path) == "1.mp3"


@needs_tools
@pytest.mark.parametrize(
    ("form", "name"),
    [
        (["-f", "flac"], "1.mp3"),
        (["-f", "mp3"], "1.wav"),
        (["-f", "wav"], "1.flac"),
        (["-f", "aiff"], "1.wav"),
        (["-c:a", "aac", "-f", "mp4"], "1.mp3"),
        (["-c:a", "alac", "-f", "mp4"], "1.flac"),
        (["-c:a", "aac", "-f", "adts"], "1.m4a"),
        (["-c:a", "aac", "-f", "mpegts"], "1.aac"),  # taken from a radio on the internet
        (["-c:a", "libopus", "-f", "webm"], "1.mp3"),  # taken from a video page
        (["-c:a", "libvorbis", "-f", "ogg"], "1.mp3"),
        (["-c:a", "wmav2", "-f", "asf"], "1.mp3"),
        (["-c:a", "alac", "-f", "caf"], "1.m4a"),
        (["-f", "w64"], "1.wav"),
        (["-c:a", "wavpack", "-f", "wv"], "1.flac"),
        (["-c:a", "mp2", "-f", "mp2"], "1.mp3"),
        (["-c:a", "ac3", "-f", "ac3"], "1.aac"),
        (["-c:a", "mp3", "-f", "avi"], "1.mp3"),
        (["-c:a", "mp3", "-f", "flv"], "1.mp3"),
    ],
    ids=lambda value: value if isinstance(value, str) else value[-1],
)
def test_a_song_with_the_wrong_ending_still_opens(tmp_path, form, name):
    silence(tmp_path / "source.tmp", 2)
    rate = ["-ar", "48000"] if "libopus" in form else []
    command = ["ffmpeg", "-v", "error", "-i", str(tmp_path / "source.tmp"), *rate, *form]
    subprocess.run([*command, str(tmp_path / name)], check=True)
    (tmp_path / "source.tmp").unlink()
    assert read_folder(tmp_path).seconds == pytest.approx(2, abs=0.2)


@needs_tools
def test_a_song_is_never_fetched_from_elsewhere(tmp_path):
    """The same file by two ways. Only the one that is on this PC opens."""
    silence(tmp_path / "1.wav")
    show = [programs.find("ffprobe"), "-v", "error", "-show_entries", "format=format_name"]
    assert b"wav" in programs.ask([*show, *programs.reading(tmp_path / "1.wav")])[0]
    other_way = f"subfile,,start,0,end,0,,:{tmp_path / '1.wav'}"
    assert programs.ask([*show, *programs.reading(other_way)])[0] == b""


@pytest.fixture
def instead(monkeypatch):
    """Run this Python code where the program would run."""
    start = subprocess.Popen

    def put(code):
        def other(_command, **options):
            return start([sys._base_executable, "-I", "-S", "-c", code], **options)

        monkeypatch.setattr(subprocess, "Popen", other)

    return put


@needs_tools
def test_a_reader_that_stops_moving_is_ended(tmp_path, monkeypatch, instead):
    silence(tmp_path / "1.wav")
    monkeypatch.setattr(programs, "PATIENCE", 0.5, raising=False)
    instead("import time; time.sleep(12)")
    began = time.monotonic()
    assert unreadable(tmp_path) == "1.wav"
    assert time.monotonic() - began < 8


@needs_tools
def test_a_slow_disc_is_waited_for(tmp_path, monkeypatch, instead):
    """It takes four times as long as a stuck program may, and it never stops moving."""
    silence(tmp_path / "1.wav")
    monkeypatch.setattr(programs, "PATIENCE", 1.0, raising=False)
    stream = {"codec_name": "pcm_s16le", "sample_rate": "44100", "channels": 2}
    told = json.dumps({"streams": [stream], "format": {"duration": "7"}})
    reads = f"file = open({str(tmp_path / '1.wav')!r}, 'rb', buffering=0)\n"
    reads += "for _ in range(20): file.read(2000); time.sleep(0.2)\n"
    instead(f"import time\n{reads}print({told!r})")
    assert read_folder(tmp_path).seconds == 7


@needs_tools
def test_an_endless_answer_is_not_kept(tmp_path):
    """A tag can be as long as the file. A real one is a few words, or a picture as text."""
    encode(tmp_path / "1.mp3")
    song = (tmp_path / "1.mp3").read_bytes()

    def tagged(size):
        text = b"\0comment\0" + b"a" * size
        frame = b"TXXX" + len(text).to_bytes(4) + bytes(2) + text
        length = bytes(len(frame) >> shift & 0x7F for shift in (21, 14, 7, 0))
        (tmp_path / "1.mp3").write_bytes(b"ID3\3\0\0" + length + frame + song)

    tagged(4 << 20)
    assert len(read_folder(tmp_path).tracks) == 1
    tagged(40 << 20)
    assert unreadable(tmp_path) == "1.mp3"
