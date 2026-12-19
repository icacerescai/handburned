"""Tell what the program sees in the burner. It only asks: nothing is written or opened."""

import tempfile
from pathlib import Path

from cdapp.disc import Disc
from cdapp.engine import Choices, Failed, Job, Listener, Tools
from cdapp.programs import Runner


def main() -> None:
    tell = Listener(
        progress=lambda progress: None,
        line=print,
        speeds=lambda offered, chosen: print(f"speed it would use: {chosen or 'not told'}"),
        ask=lambda question: question.drives[0],
    )
    with tempfile.TemporaryDirectory() as work:
        records = Path(work, "records")  # only a burn is worth keeping
        job = Job(Disc("", ""), tell, Choices(), Tools.found(), records=records)
        job.runner = Runner(Path(work))
        try:
            job.drive = job._find_drive()
            seen = job._windows_sees_a_disc()
            print(f"Windows sees a disc: {'yes' if seen else 'no'}")
            if job._look():
                job._offer_speeds()
            else:
                print("no disc in the drive")
        except Failed as failure:
            print(f"the window would say: {failure.problem.value}")


main()
