"""Install the .exe as a person would on a PC that has nothing, use it, update it and remove it.

    uv run --locked --group installer python installer/check.py

It needs the folder that build.py leaves. Everything goes to a test folder with spaces and accents,
which is removed at the end. Every window opens on a desktop of its own, which nobody sees.

The installed program gets an empty PATH and a home of its own, so it cannot find uv, Python,
ffmpeg, cdrdao, this repository or the real records. No command that writes on a disc is ever sent.
The burner is only read, and only when nobody else is using it.

The installer writes one thing outside that folder: its entry in the list of installed programs. The
check looks at it and removes it. If the program is installed for real, that entry is taken. Then
the check packs the same files once more under another identity, and does not touch the real one.
"""

import argparse
import ctypes
import json
import math
import msvcrt
import os
import re
import shutil
import stat
import statistics
import subprocess
import sys
import tempfile
import time
import wave
import winreg
from array import array
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

import build
from build import HERE, NAME, OUT, VERSION
from PyInstaller.archive.readers import CArchiveReader

from cdapp import audio
from cdapp.folder import read_folder
from cdapp.programs import Runner

TEST = Path(tempfile.gettempdir(), "José Ñandú, prueba")  # far from this repository
HOME, MUSIC = TEST / "home", TEST / "Música de prueba"
LOCAL, ROAMING = HOME / "AppData" / "Local", HOME / "AppData" / "Roaming"
PLACE = LOCAL / "Programs" / NAME  # where the installer goes by itself
RECORDS = LOCAL / NAME / "records"
SETUP = OUT / f"{NAME}-{VERSION}-setup.exe"
OLDER = "0.0.1"
INSTALLED = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
REAL, OTHER = "7C0B2C4E-5C0B-4B86-9B57-5D0F6E1B7A31", "B0C5E7B1-2A0E-4F0B-9C55-6E8C2D6F4A10"
SHORTCUT = ROAMING / rf"Microsoft\Windows\Start Menu\Programs\{NAME}.lnk"
QUIET = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
SONGS = {  # what each file is, and how ffmpeg makes it
    "01 Añil.mp3": (44100, ["-c:a", "libmp3lame", "-b:a", "192k"]),
    "02 Ventana.flac": (44100, ["-c:a", "flac", "-sample_fmt", "s16"]),
    "03 むこうの海.flac": (96000, ["-c:a", "flac", "-sample_fmt", "s32"]),  # 24 bits in FLAC
    "04 Último tren.m4a": (44100, ["-c:a", "aac", "-b:a", "192k"]),
}
EXACT = 1  # position of the song whose samples reach the disc untouched
SECONDS = 6
NO_DRIVE = ["--simulated"] if "--without-burner" in sys.argv else []  # no drive is even asked


def clean() -> dict[str, str]:
    """What the installed program sees of this PC: Windows, and a person without anything else."""
    kept = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PROGRAMDATA", "USERNAME")
    temporary = LOCAL / "Temp"
    temporary.mkdir(parents=True, exist_ok=True)
    return {name: os.environ[name] for name in kept if name in os.environ} | {
        "PATH": "",
        "USERPROFILE": str(HOME),
        "LOCALAPPDATA": str(LOCAL),
        "APPDATA": str(ROAMING),
        "TEMP": str(temporary),
        "TMP": str(temporary),
    }


def good(what: str, right: bool, seen: object = "") -> None:
    print(f"{'ok  ' if right else 'FAIL'} {what}{f': {seen}' if seen != '' else ''}", flush=True)
    if not right:
        raise SystemExit(1)


def run(*command: object, seconds: float = 90) -> int:
    """In the clean place. Starting without an administrator's question is part of the check."""
    words = list(map(str, command))
    return subprocess.run(words, env=clean(), cwd=HOME, timeout=seconds).returncode


def entry(identity: str = "") -> dict[str, object] | None:
    """What Windows has in its list. installer.iss has the identity of the real one."""
    try:
        name = rf"{INSTALLED}\{{{identity or IDENTITY}}}_is1"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, name) as key:
            values = [winreg.EnumValue(key, n) for n in range(winreg.QueryInfoKey(key)[1])]
            return {name: value for name, value, _ in values}
    except FileNotFoundError:
        return None


def powershell(*command: str, seconds: float = 180) -> str:
    call = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *command]
    done = subprocess.run(call, capture_output=True, timeout=seconds)
    text = done.stdout.decode("utf-8", "replace").strip()
    if done.returncode:
        raise SystemExit(f"{text}\n{done.stderr.decode('utf-8', 'replace')}")
    return text


def wait_for_the_burner() -> None:
    if NO_DRIVE:
        return
    limit = time.monotonic() + 300
    ask = ["tasklist", "/FI", "IMAGENAME eq cdrdao.exe"]
    while b"cdrdao.exe" in subprocess.run(ask, capture_output=True).stdout:
        if time.monotonic() > limit:
            raise SystemExit("somebody is using the burner; try later")
        time.sleep(5)


IDENTITY = OTHER if entry(REAL) else REAL


# The music, and what the repository itself makes of it


def make_music() -> None:
    MUSIC.mkdir(parents=True)
    for number, (name, (rate, form)) in enumerate(SONGS.items(), 1):
        pitch = 220 * number
        tone = f"0.4*sin(2*PI*{pitch}*t)|0.4*sin(2*PI*{pitch * 1.5}*t)"
        source = ["-f", "lavfi", "-i", f"aevalsrc={tone}:s={rate}:d={SECONDS}"]
        tags = ["-metadata", f"title={Path(name).stem[3:]}", "-metadata", f"track={number}"]
        made = [shutil.which("ffmpeg"), "-v", "error", *source, *form, *tags, str(MUSIC / name)]
        subprocess.run(made, check=True)


def samples(path: Path) -> array:
    with wave.open(str(path)) as file:
        return array("h", file.readframes(file.getnframes()))


def check_music(label: str) -> None:
    """Prepare the whole recording with the installed program, and compare it with the source."""
    wait_for_the_burner()
    result = TEST / f"result {label}"
    code = run(PLACE / f"{NAME}.exe", "--check", MUSIC, result, *NO_DRIVE)
    if not (result / "report.json").exists():
        why = RECORDS / "could-not-open.txt"
        good("it starts", False, why.read_text("utf-8") if why.exists() else code)
    report = json.loads((result / "report.json").read_text(encoding="utf-8"))
    good("the music is prepared and cdrdao reads all of it", code == 0, report.get("problem", ""))
    tools = report["tools"]
    own = [tools["ffmpeg"], *tools["cdrdao"]]
    good("ffmpeg and cdrdao are its own", all(Path(path).is_relative_to(PLACE) for path in own))
    codecs = [codec for _, codec in report["songs"]]
    good("the four kinds of file", codecs == ["mp3", "flac", "flac", "aac"], codecs)
    layout = (result / "disc.toc").read_text(encoding="ascii")
    good("a Japanese name is written as it sounds", "umi" in layout.lower())
    print("     burner:", report.get("drive") or report["drive_problem"])
    print("     disc:", report.get("disc") or report.get("drive_problem") or "none")

    ours = samples(result / "master.wav")
    start = report["master"]["starts"][EXACT] * audio.FRAME * 2
    raw = TEST / "exact.raw"
    command = [shutil.which("ffmpeg"), "-v", "error", "-y", "-i", str(MUSIC / list(SONGS)[EXACT])]
    subprocess.run([*command, "-f", "s16le", str(raw)], check=True)
    original = array("h", raw.read_bytes())
    # A song starts in the middle of a CD frame, so its first sample is looked for nearby.
    first = original[:200]
    at = next((n for n in range(start, start + 1176 * 2, 2) if ours[n : n + 200] == first), None)
    same = at is not None and ours[at : at + len(original)] == original
    good("FLAC 16/44.1 arrives sample by sample", same, f"{len(original) // 2} samples")

    work = TEST / "reference"
    if not work.exists():
        work.mkdir()
        silent = lambda *_: None  # noqa: E731
        audio.prepare(read_folder(MUSIC), shutil.which("ffmpeg"), Runner(work), silent, silent)
    reference = samples(work / "master.wav")
    good("as long as the one the repository makes", len(ours) == len(reference), len(ours) // 2)
    furthest = max(abs(a - b) for a, b in zip(ours, reference, strict=True))
    good("and it sounds the same", furthest <= 2, f"differs by at most {furthest} of 32768")
    left = ours[(start // 1176 // 75 + 8) * 75 * 1176 :: 2][:44100]  # inside the 24/96 song
    level = 20 * math.log10(math.sqrt(sum(s * s for s in left) / len(left)) / 32768)
    asked = 20 * math.log10(0.4 / 2**0.5)
    good("FLAC 24/96 keeps its loudness", abs(level - asked) < 0.1, f"{level:.2f} dB")


# The program on the screen. Not on this person's screen


def out_of_sight() -> int:
    """Run this check again on another desktop. All that it starts stays there too."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.CreateDesktopW.restype = ctypes.c_void_p
    desktop = user.CreateDesktopW(f"{NAME} check", None, None, 0, 0x10000000, None)
    if not desktop:
        raise ctypes.WinError(ctypes.get_last_error())
    words, pointer = wintypes.DWORD, wintypes.LPVOID

    class Startup(ctypes.Structure):
        _fields_ = [
            *(("size", words), ("_1", pointer), ("desktop", wintypes.LPWSTR), ("_2", pointer)),
            *(("_3", words * 7), ("flags", words), ("_4", words), ("_5", pointer)),
            ("streams", wintypes.HANDLE * 3),
        ]

    class Started(ctypes.Structure):
        _fields_ = [("process", wintypes.HANDLE), ("_1", wintypes.HANDLE), ("_2", words * 2)]

    startup, started = Startup(desktop=f"{NAME} check", flags=0x100), Started()
    startup.size = ctypes.sizeof(startup)
    for at, stream in enumerate((sys.stdin, sys.stdout, sys.stderr)):
        startup.streams[at] = msvcrt.get_osfhandle(stream.fileno())
        os.set_handle_inheritable(startup.streams[at], True)
    command = subprocess.list2cmdline([sys.executable, *sys.argv, "--here"])
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel.CreateProcessW(
        *(None, ctypes.create_unicode_buffer(command), None, None, True, 0, None, None),
        *(ctypes.byref(startup), ctypes.byref(started)),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    code = wintypes.DWORD()
    kernel.WaitForSingleObject(wintypes.HANDLE(started.process), 0xFFFFFFFF)
    kernel.GetExitCodeProcess(wintypes.HANDLE(started.process), ctypes.byref(code))
    return code.value


@contextmanager
def opened(*options: str):
    process = subprocess.Popen([str(PLACE / f"{NAME}.exe"), *options], env=clean(), cwd=HOME)
    try:
        yield process
        good("it is still open", process.poll() is None)
        use(process, f"close=^{NAME}$")
        good("it closes by itself", process.wait(20) == 0)
    finally:
        if process.poll() is None:
            process.kill()


def use(process: subprocess.Popen, *steps: str) -> None:
    listed = ", ".join("'" + step.replace("'", "''") + "'" for step in steps)
    script = str(HERE / "window.ps1").replace("'", "''")
    told = powershell("-Command", f"& '{script}' -Id {process.pid} -Steps {listed}")
    print("     " + told.replace("\r", "").replace("\n", "\n     "))


def choose(process: subprocess.Popen, folder: Path) -> None:
    """Answer the window of Windows that asks for a folder, by the numbers of its controls."""
    user = ctypes.WinDLL("user32")
    each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    owner, name = wintypes.DWORD(), ctypes.create_unicode_buffer(32)
    found = {}

    def control(handle, _) -> bool:
        user.GetClassNameW(handle, name, 32)
        found[name.value, user.GetDlgCtrlID(handle)] = handle
        return True

    def window(handle, _) -> bool:
        user.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        user.GetClassNameW(handle, name, 32)
        if owner.value == process.pid and name.value == "#32770" and user.IsWindowVisible(handle):
            user.EnumChildWindows(handle, each(control), 0)
        return True

    text, accept = ("Edit", 1152), ("Button", 1)
    limit = time.monotonic() + 20
    while not (text in found and accept in found) and time.monotonic() < limit:
        time.sleep(0.2)
        user.EnumWindows(each(window), 0)
    good("Windows asks for a folder", text in found and accept in found, "" if found else "no")
    set_text, click, hang = 0xC, 0xF5, 0x2
    done = wintypes.DWORD()
    path = ctypes.c_wchar_p(str(folder))
    user.SendMessageTimeoutW(found[text], set_text, 0, path, hang, 5000, ctypes.byref(done))
    user.PostMessageW(found[accept], click, 0, 0)


def foreign(process: subprocess.Popen) -> set[str]:
    """The libraries it has loaded that are neither its own nor of Windows."""
    loaded = powershell("-Command", f"(Get-Process -Id {process.pid}).Modules.FileName")
    good("it says which libraries it loaded", len(loaded.splitlines()) > 50)
    paths = (path for path in loaded.splitlines() if not Path(path).is_relative_to(PLACE))
    windows = os.environ["SYSTEMROOT"].lower()
    return {path for path in paths if not path.lower().startswith(windows)}


def check_window() -> None:
    with opened("--simulated") as process:
        use(process, "see=^(Choose folder|Elegir carpeta)$")
        outside = foreign(process)
        good("every library it loads is its own or of Windows", not outside, outside or "")
        use(process, "press=^(Choose folder|Elegir carpeta)$")
        choose(process, MUSIC)
        use(process, f"see={Path(list(SONGS)[-1]).stem[3:]}", "press=^(Burn|Grabar)$")
        good("it reads a folder chosen in its window", True)
        # That window belongs to Windows, which adds to it what this PC has, such as OneDrive.
        brought = foreign(process)
        print("     Windows added to it:", *(Path(path).name for path in brought) or ["nothing"])
        check_music("clean")  # meanwhile: the simulated burn lasts a minute
        use(process, "see=^(Your CD is ready|Tu CD est. listo)$")
        good("the simulated burn reaches its end", True)
        outside = foreign(process) - brought
        good("nor does it load any other later", not outside, outside or "")
        before = (PLACE / f"{NAME}.exe").stat()
        refused = run(SETUP, *QUIET)
        untouched = (PLACE / f"{NAME}.exe").stat() == before
        good("setup does not touch it while it is open", refused != 0 and untouched, refused)
    if not NO_DRIVE:
        wait_for_the_burner()
        with opened() as process:
            use(
                process,
                "see=^(Blank CD|CD vac|This (CD|disc) |Este (CD|disco) |.* (ready|lista)[.])",
            )


def check_start() -> None:
    """How long until it can be used, with the drawing of the opening and without waiting for it."""
    script = str(HERE / "opening.ps1")
    call = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]
    call[0] = shutil.which("powershell")
    call += ["-Program", str(PLACE / f"{NAME}.exe"), "-Name", NAME]
    call += ["-Simulated", "-Times"] if NO_DRIVE else ["-Times"]

    def times(count: int, *options: str) -> list[int]:
        wait_for_the_burner()
        done = subprocess.run([*call, str(count), *options], env=clean(), capture_output=True)
        if done.returncode:
            good("it can be used", False, done.stderr.decode("utf-8", "replace"))
        return [int(line.split()[1]) for line in done.stdout.decode().splitlines()]

    print(f"     usable the first time after installing: {times(1)[0]} ms")
    kinds = {"with the opening": [], "skipping it": ["-Skip"]}
    taken = {kind: [] for kind in kinds}
    for _ in range(3):  # by turns, so that a busy moment falls on both
        for kind, options in kinds.items():
            taken[kind] += times(2, *options)
    for kind, all_of_them in taken.items():
        middle = statistics.median(all_of_them)
        print(f"     usable {kind}: {middle:.0f} ms, from {min(all_of_them)} to {max(all_of_them)}")


def check_private() -> None:
    """Nothing of the PC that built it: its names, its folders, the music that was burned on it."""
    home = Path.home()
    texts = [os.environ["USERNAME"], os.environ["COMPUTERNAME"], str(home), str(build.ROOT)]
    burned = Path(os.environ["LOCALAPPDATA"], NAME, "records").glob("*.names.json")
    for record in burned:
        names = {name for pair in json.loads(record.read_text("utf-8")) for name in pair}
        # One word, or "Track 2", is also in programs that have nothing to do with it.
        texts += [
            name
            for name in names
            if name.lower() != "unknown artist" and " " in name and len(name) > 8
        ]
    wanted = {form.lower() for text in texts for form in (text, text.replace("\\", "/"))}
    forms = [word.encode(code) for word in wanted for code in ("utf-8", "utf-16-le")]
    pattern = re.compile(b"|".join(map(re.escape, sorted(forms, key=len, reverse=True))))

    found, count = [], 0
    # Setup writes unins000.dat where it installs, with the folders of that PC.
    # tools/ comes verbatim from SHA-256-pinned upstream zips (msys-2.0.dll contains "runneradmin").
    carried = [
        path
        for path in PLACE.rglob("*")
        if path.is_file()
        and path.name != "unins000.dat"
        and not path.is_relative_to(PLACE / "tools")
    ]
    for file in carried:
        count += 1
        found += [(file.name, hit) for hit in set(pattern.findall(file.read_bytes().lower()))]
    program = CArchiveReader(str(PLACE / f"{NAME}.exe"))
    for name, (*_, kind) in program.toc.items():
        if kind == "z":  # the modules of Python, compressed
            modules = program.open_embedded_archive(name)
            for module in modules.toc:
                count += 1
                data = (modules.extract(module, raw=True) or b"").lower()
                found += [(module, hit) for hit in set(pattern.findall(data))]
        else:
            data = program.extract(name)
            data = data if isinstance(data, bytes) else b""
            found += [(name, hit) for hit in set(pattern.findall(data.lower()))]
    good(f"nothing of this PC in {count} files and modules, {len(wanted)} texts", not found, found)


def check_broken() -> None:
    """A copy that lost a file says so in plain words, and leaves the reason beside the records."""
    reason = RECORDS / "could-not-open.txt"
    # One is needed before the opening is drawn, and the other is read behind it.
    for lost in ("PySide6/QtWidgets.pyd", "unicodedata.pyd"):
        file = PLACE / "_internal" / lost
        file.rename(away := file.with_suffix(".away"))
        process = subprocess.Popen([str(PLACE / f"{NAME}.exe"), *NO_DRIVE], env=clean(), cwd=HOME)
        try:
            use(process, "see=could-not-open.txt")
        finally:
            process.kill()
            process.wait()
            away.rename(file)
        explained = file.stem in reason.read_text("utf-8")
        good(f"without {file.name} it explains itself, and writes the reason", explained)
        reason.unlink()


# Installing and removing


def check_licences() -> None:
    texts = PLACE / "licences"
    said, count = (texts / "CONTENTS.md").read_text("utf-8"), len(list(texts.rglob("*.txt")))
    good("it brings its licences", "ffmpeg" in said and count > 100, f"{count} texts")


def install(setup: Path, version: str) -> None:
    good(f"{version} installs", run(setup, *QUIET) == 0)
    listed = entry() or {}
    good("Windows lists it", listed.get("DisplayVersion") == version, listed.get("DisplayName"))
    good("in the folder of this person", Path(listed["InstallLocation"]) == PLACE)
    good("it is in the Start menu", SHORTCUT.exists(), SHORTCUT.name)


def uninstall(*options: str) -> None:
    uninstaller = PLACE / "unins000.exe"
    with held(PLACE / "tools" / "cdrdao" / "cdrdao.exe"):
        run(uninstaller, *QUIET)
        good("it does not uninstall while cdrdao works", (PLACE / f"{NAME}.exe").exists())
    run(uninstaller, *QUIET, *options)
    limit = time.monotonic() + 20  # the uninstaller ends in a copy of itself
    copies = LOCAL / "Temp"
    # It cannot delete itself, so Inno marks that copy as done and the next uninstaller removes it.
    expected = ["is-*-uninstall.tmp", "*/_unins-done.tmp", "*/_unins.tmp"]

    def others() -> list[str]:
        found = [path.relative_to(copies) for path in copies.rglob("*")]
        return [str(path) for path in found if not any(path.match(name) for name in expected)]

    while (PLACE.exists() or entry() or others()) and time.monotonic() < limit:
        time.sleep(0.2)
    left = [str(path.relative_to(TEST)) for path in PLACE.rglob("*")] if PLACE.exists() else []
    good("nothing of the program is left", not left and not PLACE.exists(), left or "")
    good("nor in the temporary folder, but its own copy", not others(), others() or "")
    good("nor in Windows", entry() is None and not SHORTCUT.exists())


@contextmanager
def held(path: Path):
    """What Windows does with a program that is running: nobody else may write in its file."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle = kernel.CreateFileW(str(path), 0x80000000, 1 | 4, None, 3, 0, None)
    try:
        yield
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def records() -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in RECORDS.glob("*")}


def left_behind() -> list[str]:
    """Without what Windows itself keeps in any new home."""
    files = (path.relative_to(HOME) for path in HOME.rglob("*") if path.is_file())
    return sorted(str(path) for path in files if "Microsoft" not in path.parts)


def forget() -> None:
    """Remove the test folder. Windows makes its Start menu read-only."""

    def insist(remove, path, _error) -> None:
        os.chmod(path, stat.S_IWRITE)
        remove(path)

    if TEST.exists():
        shutil.rmtree(TEST, onexc=insist)


def main() -> None:
    global SETUP
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", action="store_true", help="leave the test folder")
    parser.add_argument("--without-burner", action="store_true", help="touch no drive at all")
    parser.add_argument("--here", action="store_true", help="on this desktop, with its windows")
    chosen = parser.parse_args()
    if not chosen.here:
        raise SystemExit(out_of_sight())
    sys.stdout.reconfigure(encoding="utf-8")
    if entry():
        raise SystemExit(f"a check did not end well: {entry()['UninstallString']}")
    if not SETUP.exists():
        raise SystemExit("run build.py first")
    forget()
    try:
        # Windows' folder picker may look for the desktop in this synthetic profile.
        (HOME / "Desktop").mkdir(parents=True)
        make_music()
        if IDENTITY is OTHER:
            print(f"{NAME} is installed for real on this PC and stays as it is.")
            print(f"{SETUP.name} is not opened. The same files are, under another identity.")
            SETUP = build.pack(out=TEST / "other identity", identity=OTHER)
        print(f"\n{SETUP.name}, {build.megabytes(SETUP)}, on a PC with nothing")
        print(f"sha256 {build.sha256(SETUP)}")
        install(SETUP, VERSION)
        check_licences()
        check_private()
        check_start()
        check_window()
        check_broken()
        before = records()
        good("each time it prepares a disc it leaves a record", len(before) > 0)
        uninstall()
        good("the records are kept", records() == before)
        print("     left:", *left_behind(), sep="\n       ")

        print("\nan older version, and the new one over it")
        older = build.pack(OLDER, TEST, "zip/1", IDENTITY)
        install(older, OLDER)
        (extra := PLACE / "_internal" / "only in the old one.txt").touch()
        with held(PLACE / "tools" / "cdrdao" / "cdrdao.exe"):
            good(
                "it does not update while cdrdao works", run(SETUP, *QUIET) != 0 and extra.exists()
            )
        install(SETUP, VERSION)
        good("nothing of the old one stays", not extra.exists())
        good("the records are still there", records() == before)
        check_music("updated")
        uninstall("/RECORDS=delete")
        copies = list((LOCAL / "Temp").glob("is-*-uninstall.tmp"))
        good("the copy of the first uninstaller is gone, only the last one stays", len(copies) == 1)
        good("the records go when asked", not RECORDS.exists(), left_behind() or "nothing left")
    finally:
        if (PLACE / "unins000.exe").exists():
            run(PLACE / "unins000.exe", *QUIET)
            time.sleep(3)
        if not chosen.keep:
            forget()
    print("\neverything is right")


if __name__ == "__main__":
    main()
