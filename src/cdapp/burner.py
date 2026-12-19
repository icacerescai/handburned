"""The real burner, as the window sees it. The work happens in a thread of its own."""

import queue
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .burning import Progress, Stage
from .disc import Disc
from .engine import Choices, Job, Listener
from .watch import Seen, Watch


class RealBurner(QObject):
    progress = Signal(object)  # Progress
    printed = Signal(str)  # technical lines, for people who ask to see them
    speeds = Signal(list, object)  # offered for the disc, and the one chosen for it or None
    seen = Signal(object)  # Seen: the burner and its disc, while nothing is being burned
    faster = 1
    _told = Signal(object, str, tuple)  # job, which signal, values; crosses to the window's thread
    _saw = Signal(object, object)  # which watch, Seen
    _rested = Signal(object)  # the thread that let go of the burner

    def __init__(self, parent=None, make_job=Job, make_watch=Watch):
        super().__init__(parent)
        self.choices = Choices()
        self._make_job, self._make_watch = make_job, make_watch
        self._watch: Watch | None = None
        self._watching = False
        self._job: Job | None = None
        self._thread: threading.Thread | None = None
        self._answers: queue.Queue = queue.Queue()
        self.record: Path | None = None  # of the last burn
        self._told.connect(self._pass_on)
        self._saw.connect(self._pass_on_seen)
        self._rested.connect(self._watch_again)

    def watch(self) -> None:
        """Notice the burner and the disc from now on, except while a job uses them."""
        self._watching = True
        self._watch = self._make_watch(lambda seen: self._saw.emit(made, seen))
        made = self._watch
        made.start()

    def _pass_on_seen(self, watch: Watch, seen: Seen) -> None:
        if watch is self._watch:
            self.seen.emit(seen)

    def _watch_again(self, thread: threading.Thread) -> None:
        if self._watching and thread is self._thread:
            self.watch()

    def start(self, disc: Disc) -> None:
        answers = self._answers = queue.Queue()

        def tell(name: str):
            return lambda *values: self._told.emit(job, name, values)

        def ask(question: Progress):
            self._told.emit(job, "progress", (question,))
            while not job.cancelled.is_set():
                try:
                    stage, answer = answers.get(timeout=0.1)
                except queue.Empty:
                    continue
                if stage is question.stage:
                    return answer
            return None

        job = self._make_job(
            disc, Listener(tell("progress"), tell("printed"), tell("speeds"), ask), self.choices
        )
        before, watch, self._watch = self._thread, self._watch, None
        if watch:
            watch.stop()

        def work():
            if before:
                before.join()  # a cancelled job lets go of the burner first
            if watch:
                watch.join()
            job.run()
            self._rested.emit(threading.current_thread())

        self._job, self.record = job, job.record.path
        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def answer(self, stage: Stage, value) -> None:
        self._answers.put((stage, value))

    def stop(self) -> bool:
        """False when it is too late, because the laser is working."""
        if self._job and not self._job.cancel():
            return False
        self._job = None
        return True

    def wait(self, seconds: float) -> None:
        """Give what is still running time to tidy up before the program closes."""
        self._watching = False
        if self._watch:
            self._watch.stop()
            self._watch.join(seconds)
        if self._thread:
            self._thread.join(seconds)

    def _pass_on(self, job: Job, name: str, values: tuple) -> None:
        if job is not self._job:
            return  # it was cancelled while this was on its way
        if name == "progress" and values[0].stage.over:
            self._job = None
        getattr(self, name).emit(*values)
