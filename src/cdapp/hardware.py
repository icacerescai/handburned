"""Questions for the drive through Windows. All of them only read."""

import ctypes
import struct
from contextlib import contextmanager
from ctypes import wintypes

from .cdrdao import ONE_SPEED

CHECK_DISC = 0x2D0800  # IOCTL_STORAGE_CHECK_VERIFY2
READ_TOC = 0x24000  # IOCTL_CDROM_READ_TOC
RAW_READ = 0x2403E  # IOCTL_CDROM_RAW_READ
GET_PERFORMANCE = 0x24070  # IOCTL_CDROM_GET_PERFORMANCE
WRITE_SPEEDS = (2).to_bytes(4, "little")  # CdromWriteSpeedRequest
NO_DISC = {21, 1112}  # ERROR_NOT_READY, ERROR_NO_MEDIA_IN_DRIVE
LARGEST_CD = 450_000  # frames; a longer disc is not a CD

GENERIC_READ, READ_ATTRIBUTES = 0x80000000, 0x80
SHARED, OPEN_EXISTING = 3, 3


class DriveGone(Exception):
    pass


def has_disc(device: str) -> bool:
    """False only when Windows is sure. cdrdao looks at anything else."""
    try:
        _ask(device, CHECK_DISC, access=READ_ATTRIBUTES)
    except OSError as error:
        return error.winerror not in NO_DISC
    return True


def write_speeds(device: str) -> list[int]:
    """What this burner offers for the disc in it, slowest first. Empty if it does not say."""
    try:
        return parse_speeds(_ask(device, GET_PERFORMANCE, WRITE_SPEEDS))
    except (OSError, DriveGone):
        return []


def parse_speeds(data: bytes) -> list[int]:
    """MMC write speed descriptors: an 8-byte header, then 16 bytes for each speed."""
    size = min(len(data), int.from_bytes(data[:4], "big") + 4)
    speeds = set()
    for at in range(8, size - 15, 16):
        last_frame = int.from_bytes(data[at + 4 : at + 8], "big")
        speed = round(int.from_bytes(data[at + 12 : at + 16], "big") / ONE_SPEED)
        if last_frame < LARGEST_CD and speed:
            speeds.add(speed)
    return sorted(speeds)


def read_toc(device: str) -> tuple[list[int], int]:
    """Where each song starts on the disc, and where the last one ends, in CD frames."""
    return parse_toc(_ask(device, READ_TOC, size=804))


def parse_toc(data: bytes) -> tuple[list[int], int]:
    if len(data) < 12:
        raise ValueError("the table of contents is too short")
    count = data[3] - data[2] + 1
    if data[2] != 1 or not 1 <= count <= 99 or len(data) < 4 + (count + 1) * 8:
        raise ValueError("the table of contents has an impossible number of songs")
    marks = []
    for index in range(count + 1):
        entry = data[4 + index * 8 : 12 + index * 8]
        if entry[2] != (index + 1 if index < count else 0xAA):
            raise ValueError("the table of contents is out of order")
        # Windows counts from the start of the disc, 150 frames before the first song.
        marks.append(entry[5] * 4500 + entry[6] * 75 + entry[7] - 150)
    return marks[:-1], marks[-1]


def read_sound(device: str, sector: int, count: int) -> bytes:
    """The music as it is on the disc, 2352 bytes in each sector. At most 27 sectors."""
    audio = 2  # TRACK_MODE_TYPE CDDA; the place is told as if sectors had 2048 bytes
    asked = struct.pack("<qII", sector * 2048, count, audio)
    return _ask(device, RAW_READ, asked, size=count * 2352)


@contextmanager
def awake():
    """Keep the PC from going to sleep in the middle of a burn."""
    until_changed, system = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(until_changed | system)
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(until_changed)


def _ask(device: str, code: int, data=b"", size: int = 2048, access: int = GENERIC_READ) -> bytes:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    word, pointer, handle_type = wintypes.DWORD, wintypes.LPVOID, wintypes.HANDLE
    kernel.CreateFileW.restype = handle_type
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, word, word, pointer, word, word, handle_type]
    kernel.DeviceIoControl.argtypes = [
        *(handle_type, word, pointer, word, pointer, word),
        ctypes.POINTER(word),
        pointer,
    ]
    kernel.CloseHandle.argtypes = [handle_type]
    handle = kernel.CreateFileW(rf"\\.\{device}", access, SHARED, None, OPEN_EXISTING, 0, None)
    if handle == handle_type(-1).value:
        raise DriveGone(device)
    try:
        answer, count = ctypes.create_string_buffer(size), word()
        if not kernel.DeviceIoControl(
            handle, code, data, len(data), answer, size, ctypes.byref(count), None
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return answer.raw[: count.value]
    finally:
        kernel.CloseHandle(handle)
