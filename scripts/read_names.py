"""Read the names on a finished CD and compare them with what was asked for.

It only reads. It never writes, erases or opens the tray. Put the finished disc in the burner and
run it. It uses the newest burn that has a record, or the record file given after its name.
"""

import sys
import tempfile
from pathlib import Path

from cdapp import readback
from cdapp.disc import Disc
from cdapp.engine import Choices, Failed, Job, Listener, Tools
from cdapp.programs import ProgramFailed, Runner
from cdapp.record import usual_folder


def main(arguments: list[str], tools: Tools | None = None) -> int:
    sys.stdout.reconfigure(errors="backslashreplace")
    record = Path(arguments[0]) if arguments else readback.last_burn(usual_folder())
    wanted = readback.asked_for(record) if record else []
    if not wanted:
        print("There is no record of a burn with names, so there is nothing to compare with.")
        return 2
    tell = Listener(
        progress=lambda progress: None,
        line=lambda text: None,
        speeds=lambda offered, chosen: None,
        ask=lambda question: question.drives[0],
    )
    with tempfile.TemporaryDirectory() as work:
        job = Job(Disc("", ""), tell, Choices(), tools or Tools.found(), records=Path(work, "r"))
        job.runner = Runner(Path(work))
        if not job.tools:
            print("cdrdao or ffmpeg is missing.")
            return 2
        try:
            job.drive = job._find_drive()
            print(f"Reading the disc in {job.drive.device} {job.drive.name}. Nothing is written.")
            said = job._cdrdao("cdtext", "-v", "4", timeout=90)
        except Failed as failure:
            print(f"The burner cannot be used now: {failure.problem.value}.")
            return 2
        except ProgramFailed as error:
            print("The disc could not be read. Is the finished CD in the burner?")
            print(error.output.strip()[-300:])
            return 2
    print(f"Compared with the burn of {record.stem[:16]}.\n")
    good, lines = readback.compare(wanted, said)
    print("\n".join(lines))
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
