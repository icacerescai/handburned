"""What Windows knows about the CD drives plugged in. Nothing here makes a disc spin."""

import ctypes
import string
from ctypes import wintypes

from . import hardware

DRIVE_CDROM = 5
QUERY_PROPERTY = 0x2D1400  # IOCTL_STORAGE_QUERY_PROPERTY
GET_CONFIGURATION = 0x24058  # IOCTL_CDROM_GET_CONFIGURATION
ALL_FEATURES = bytes(24)  # from the first one, whatever the disc
WRITES_CDS = {0x2D, 0x2E}  # MMC features: track at once, and mastering
VIRTUAL = {14, 15}  # buses of drives that are only a file
CDROM_CLASS = "{4D36E965-E325-11CE-BFC1-08002BE10318}"
FAILED_START, FAILED_REPORT = 10, 43  # what a USB device shows when it lacks power
MAKERS = {"HL-DT-ST": "LG", "MATSHITA": "Panasonic", "TSSTCORP": "Samsung", "SLIMTYPE": "Lite-On"}


def letters() -> list[str]:
    kernel = ctypes.windll.kernel32
    used = kernel.GetLogicalDrives()
    return [
        f"{letter}:"
        for bit, letter in enumerate(string.ascii_uppercase)
        if used >> bit & 1 and kernel.GetDriveTypeW(f"{letter}:\\") == DRIVE_CDROM
    ]


def burner(device: str) -> str | None:
    """The maker of this burner, or None if it only reads. Empty when it does not say."""
    maker, bus = parse_description(
        hardware._ask(device, QUERY_PROPERTY, bytes(12), access=hardware.READ_ATTRIBUTES)
    )
    if bus in VIRTUAL:
        return None
    try:
        features = parse_features(hardware._ask(device, GET_CONFIGURATION, ALL_FEATURES, size=8192))
    except OSError:
        return maker  # cdrdao will find out when it matters
    return maker if not features or features & WRITES_CDS else None


def parse_description(data: bytes) -> tuple[str, int]:
    """STORAGE_DEVICE_DESCRIPTOR: the maker, and the bus of the drive."""
    at = int.from_bytes(data[12:16], "little")
    words = data[at:].split(b"\0")[0].decode("ascii", "ignore").split() if at else []
    maker = words[0] if words else ""
    if maker.upper() in ("", "GENERIC", "USB"):
        maker = ""
    return MAKERS.get(maker.upper(), maker), int.from_bytes(data[28:32], "little")


def parse_features(data: bytes) -> set[int]:
    """MMC feature codes: an 8-byte header, then each feature with the length of its details."""
    found, at = set(), 8
    while at + 4 <= len(data):
        found.add(int.from_bytes(data[at : at + 2], "big"))
        at += 4 + data[at + 3]
    return found


def disc_count(device: str) -> int | None:
    """A number that changes with each disc, or None while there is no disc ready."""
    try:
        answer = hardware._ask(device, hardware.CHECK_DISC, size=4, access=hardware.READ_ATTRIBUTES)
    except OSError as error:
        if getattr(error, "winerror", None) in hardware.NO_DISC:
            return None
        raise
    return int.from_bytes(answer, "little")


def cdrdao_at_work() -> bool:
    """A burn goes on by itself if its window closes, and nobody may disturb it."""

    class Process(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("numbers", wintypes.DWORD * 2),
            ("heap", ctypes.c_void_p),
            ("more", wintypes.DWORD * 5),
            ("name", wintypes.WCHAR * 260),
        ]

    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for step in (kernel.Process32FirstW, kernel.Process32NextW, kernel.CloseHandle):
        step.argtypes = [wintypes.HANDLE, ctypes.c_void_p][: 1 if step is kernel.CloseHandle else 2]
    listed, process = kernel.CreateToolhelp32Snapshot(2, 0), Process(ctypes.sizeof(Process))
    if listed == wintypes.HANDLE(-1).value:
        return False
    try:
        more = kernel.Process32FirstW(listed, ctypes.byref(process))
        while more:
            if process.name.lower() == "cdrdao.exe":
                return True
            more = kernel.Process32NextW(listed, ctypes.byref(process))
    finally:
        kernel.CloseHandle(listed)
    return False


def devices() -> list[tuple[str, str, int]]:
    """Class, identifier and problem (0 if none) of everything connected to this PC now."""

    class Device(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("kind", ctypes.c_byte * 16),
            ("node", wintypes.DWORD),
            ("reserved", ctypes.c_void_p),
        ]

    setup, config = ctypes.WinDLL("setupapi"), ctypes.WinDLL("cfgmgr32")
    pointer, number = ctypes.c_void_p, wintypes.DWORD
    setup.SetupDiGetClassDevsW.restype = pointer
    setup.SetupDiGetClassDevsW.argtypes = [pointer, wintypes.LPCWSTR, pointer, number]
    setup.SetupDiEnumDeviceInfo.argtypes = [pointer, number, pointer]
    setup.SetupDiDestroyDeviceInfoList.argtypes = [pointer]
    present, every_class, has_problem = 0x2, 0x4, 0x400
    listed = setup.SetupDiGetClassDevsW(None, None, None, present | every_class)
    if listed in (None, pointer(-1).value):
        return []
    found, device = [], Device(ctypes.sizeof(Device))
    try:
        while setup.SetupDiEnumDeviceInfo(listed, len(found), ctypes.byref(device)):
            status, problem, name = number(), number(), ctypes.create_unicode_buffer(400)
            config.CM_Get_DevNode_Status(
                ctypes.byref(status), ctypes.byref(problem), device.node, 0
            )
            config.CM_Get_Device_IDW(device.node, name, 400, 0)
            kind = ctypes.create_unicode_buffer(40)
            ctypes.windll.ole32.StringFromGUID2(ctypes.byref(device.kind), kind, 40)
            problem = problem.value if status.value & has_problem else 0
            found.append((kind.value.upper(), name.value.upper(), problem))
    finally:
        setup.SetupDiDestroyDeviceInfoList(listed)
    return found


def stuck_burner(found: list[tuple[str, str, int]]) -> bool:
    """Windows knows there is a CD drive, and it does not work."""
    return any(kind == CDROM_CLASS and problem for kind, _, problem in found)


def stuck_usb(found: list[tuple[str, str, int]]) -> bool:
    """Something on USB did not start. It may be a burner without enough power."""
    return any(
        name.startswith("USB") and problem in (FAILED_START, FAILED_REPORT)
        for _, name, problem in found
    )
