"""Noticing the burner and the disc, against a pretended Windows and a fake cdrdao."""

import threading
import time

import pytest
from test_engine import BLANK, HEADER, NOT_READY, USED, Bench
from test_folder import needs_tools

from cdapp import hardware, plugged
from cdapp.disc import Disc
from cdapp.watch import TRIES, Kind, Seen, Watch

ASUS = Seen(Kind.READY, "ASUS")
CDROM, USB = plugged.CDROM_CLASS, "{36FC9E60-C465-11CF-8056-444553540000}"


class Plugged:
    """What Windows would say. `discs` holds the number of the disc in each burner."""

    def __init__(self):
        self.makers, self.discs, self.connected, self.working = {"E:": "ASUS"}, {}, [], False
        self.asked = []

    def letters(self):
        return list(self.makers)

    def burner(self, device):
        self.asked.append(device)
        if self.makers[device] == "silent":
            raise OSError("it does not answer")
        return self.makers[device]

    def disc_count(self, device):
        if self.discs.get(device) == "busy":
            raise OSError("somebody else is using it")
        return self.discs.get(device)

    def devices(self):
        return self.connected

    def cdrdao_at_work(self):
        return self.working


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path, Disc("", ""))


@pytest.fixture
def watch(bench):
    told = []
    made = Watch(told.append, Plugged(), bench.job.tools.cdrdao, (0.01, 0.01))
    made.windows, made.told = made._windows, told

    def look(*answers):
        if answers:
            bench.script["disk-info"] = [list(answer) for answer in answers]
            bench.save_script()
        return made.look()

    made.sees, made.bench = look, bench
    return made


def test_the_burner_is_there_and_waits_for_a_disc(watch):
    assert watch.sees() == ASUS
    assert watch.bench.verbs == []


def test_a_blank_disc_is_read_once(watch):
    watch.windows.discs["E:"] = 7
    for _ in range(5):
        seen = watch.sees([0, BLANK]) if not watch.bench.calls else watch.sees()
        assert (seen.kind, seen.frames) == (Kind.BLANK, 359845)
    assert watch.bench.calls == [["disk-info", "--device", "E:", "--driver", "generic-mmc"]]
    assert watch.told == [Seen(Kind.READING, "ASUS")]
    assert watch.windows.asked == ["E:"]


def test_another_disc_is_noticed_and_so_is_an_open_tray(watch):
    watch.windows.discs["E:"] = 7
    assert watch.sees([0, BLANK], [0, USED]).kind is Kind.BLANK
    watch.windows.discs["E:"] = None
    assert watch.sees() == ASUS
    watch.windows.discs["E:"] = 9
    assert watch.sees().kind is Kind.USED
    assert watch.bench.verbs == ["disk-info"] * 2


@pytest.mark.parametrize(
    ("info", "kind"),
    [
        ([0, USED], Kind.USED),
        (
            [0, BLANK.replace("CD-RW                : no", "CD-RW                : yes")],
            "rewritable",
        ),
        ([0, BLANK.replace("Ritek Co.", "n/a")], Kind.OTHER),
        ([0, HEADER], Kind.OTHER),
        ([1, "ERROR: no"], Kind.OTHER),
    ],
    ids=["used", "rewritable", "no maker", "no answer about it", "failed"],
)
def test_the_wrong_disc_is_told(watch, info, kind):
    watch.windows.discs["E:"] = 1
    assert watch.sees(info).kind is Kind(kind)


def test_a_disc_that_is_slow_to_start_is_not_asked_for_ever(watch):
    watch.windows.discs["E:"] = 1
    seen = [watch.sees([1, NOT_READY]).kind] + [watch.sees().kind for _ in range(TRIES + 2)]
    assert seen[: TRIES - 1] == [Kind.READING] * (TRIES - 1)
    assert set(seen[TRIES - 1 :]) == {Kind.OTHER}
    assert len(watch.bench.calls) == TRIES


def test_nothing_is_asked_while_a_burn_goes_on(watch):
    """Its window may have been closed, and cdrdao goes on alone."""
    watch.windows.working, watch.windows.discs["E:"] = True, 3
    assert watch.sees() is None
    assert watch.windows.asked == watch.bench.calls == []


def test_a_drive_that_is_busy_keeps_what_was_seen(watch):
    watch.windows.discs["E:"] = 3
    blank = watch.sees([0, BLANK])
    watch.windows.discs["E:"] = "busy"
    assert watch.sees() == blank


def test_without_any_burner(watch):
    watch.windows.makers = {}
    assert watch.sees() == Seen(Kind.NOT_SEEN)
    watch.windows.connected = [(USB, "USB\\VID_0000&PID_0002\\1", 43)]
    assert watch.sees() == Seen(Kind.STUCK_USB)
    watch.windows.connected.append((CDROM, "USBSTOR\\CDROM&VEN_ASUS", 10))
    assert watch.sees() == Seen(Kind.STUCK)


def test_other_troubles_of_the_pc_are_not_the_burner(watch):
    watch.windows.makers = {}
    watch.windows.connected = [
        (USB, "USB\\VID_1234\\1", 22),  # turned off on purpose
        (USB, "USB\\VID_1234\\2", 28),  # without a driver, which burners never need
        (USB, "SWD\\GAMEPAD", 10),
        (CDROM, "USBSTOR\\CDROM", 0),
    ]
    assert watch.sees() == Seen(Kind.NOT_SEEN)


def test_a_drive_that_only_reads(watch):
    watch.windows.makers = {"D:": None}
    assert watch.sees() == Seen(Kind.READS_ONLY)
    watch.windows.makers["E:"] = "LG"
    assert watch.sees() == Seen(Kind.READY, "LG")


def test_a_drive_just_connected_gets_a_moment(watch):
    watch.windows.makers["E:"] = "silent"
    assert watch.sees() is None
    assert watch.sees() == Seen(Kind.STUCK)
    watch.windows.makers["E:"] = "ASUS"
    assert watch.sees() == ASUS


def test_unplugging_and_plugging(watch):
    assert watch.sees() == ASUS
    watch.windows.makers = {}
    assert watch.sees() == Seen(Kind.NOT_SEEN)
    watch.windows.makers = {"F:": "LG"}
    assert watch.sees() == Seen(Kind.READY, "LG")


def test_with_two_burners_the_blank_disc_counts(watch):
    watch.windows.makers["F:"] = "LG"
    watch.windows.discs = {"E:": 1, "F:": 1}
    assert watch.sees([0, USED], [0, BLANK]).maker == "LG"


def test_it_tells_only_what_changes_and_stops(watch):
    watch.start()
    limit = time.monotonic() + 5
    while not watch.told and time.monotonic() < limit:
        time.sleep(0.01)
    time.sleep(0.1)
    assert watch.told == [ASUS]
    watch.stop()
    watch.join(5)
    watch.windows.makers = {}
    time.sleep(0.05)
    assert watch.told == [ASUS]
    assert not any(thread is watch._thread for thread in threading.enumerate())


def test_stopping_in_the_middle_of_a_look(watch):
    """The burner is free at once for the burn that waits for it."""
    stuck = [*watch._writer[:3], "-c", "import time; time.sleep(60)"]
    watch._writer, watch.windows.discs["E:"] = stuck, 1
    watch.start()
    while not watch.told:
        time.sleep(0.01)
    watch.stop()
    watch.join(5)
    assert not watch._thread.is_alive()
    assert watch.told == [Seen(Kind.READING, "ASUS")]


pytestmark = needs_tools


# What Windows answers.


def description(maker, bus):
    head = bytearray(40)
    head[12], head[28] = 40, bus
    return bytes(head) + maker.encode() + b"\0"


@pytest.mark.parametrize(
    ("maker", "shown"),
    [("ASUS    ", "ASUS"), ("HL-DT-ST", "LG"), ("Generic ", ""), ("", "")],
)
def test_the_maker_of_the_burner(maker, shown):
    assert plugged.parse_description(description(maker, 7)) == (shown, 7)


def features(*codes):
    return bytes(8) + b"".join(code.to_bytes(2, "big") + b"\x01\x04" + bytes(4) for code in codes)


@pytest.fixture
def answers(monkeypatch):
    def give(about, able):
        def ask(_device, code, *_more, **_options):
            answer = about if code == plugged.QUERY_PROPERTY else able
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(hardware, "_ask", ask)

    return give


def test_only_drives_that_write_cds_are_burners(answers):
    asus = description("ASUS", 7)
    answers(asus, features(0x00, 0x1E, 0x2D, 0x2E))
    assert plugged.burner("E:") == "ASUS"
    answers(asus, features(0x00, 0x1E))
    assert plugged.burner("E:") is None
    answers(asus, OSError("an old drive"))
    assert plugged.burner("E:") == "ASUS"
    answers(description("Msft", 15), features(0x2D))  # a disc image opened in Windows
    assert plugged.burner("E:") is None


def test_the_number_of_the_disc(answers):
    answers(b"", (7).to_bytes(4, "little"))
    assert plugged.disc_count("E:") == 7
    empty = OSError("not ready")
    empty.winerror = 21
    answers(b"", empty)
    assert plugged.disc_count("E:") is None
    empty.winerror = 5
    with pytest.raises(OSError):
        plugged.disc_count("E:")


def test_windows_lists_what_is_connected():
    """Real questions to Windows, and none to a drive."""
    found = plugged.devices()
    assert found and all(kind.startswith("{") and name for kind, name, _ in found)
    assert plugged.cdrdao_at_work() in (True, False)
    assert all(len(letter) == 2 for letter in plugged.letters())
