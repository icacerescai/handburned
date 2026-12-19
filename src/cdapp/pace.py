"""How much of the disc to show as burned: time gone, gently corrected by the burner's reports."""

# Three real burns at 24x, of 459, 459 and 538 MB, took 229, 231 and 254 seconds.
OPENING_AND_CLOSING = 90  # seconds
REAL_SHARE = 0.8  # of the nominal speed
USUAL_SPEED = 16
SLOWS_AT = 0.9
MOST = 0.99  # the last bit waits for the burner to say that it has finished


class Pace:
    def __init__(self, music_seconds: float, speed: int | None = None):
        writing = music_seconds / (REAL_SHARE * (speed or USUAL_SPEED))
        self.total = OPENING_AND_CLOSING + writing
        self.shown = 0.0
        self.sent = 0.0

    def report(self, sent: float) -> None:
        self.sent = sent

    def tick(self, seconds: float) -> None:
        """Move on. A report changes the speed, never the position."""
        correction = min(2.0, max(0.25, 1 + 5 * (self.sent - self.shown)))
        braking = min(1.0, (1 - self.shown) / (1 - SLOWS_AT))
        self.shown = min(MOST, self.shown + seconds / self.total * correction * braking)

    @property
    def left(self) -> float:
        return (1 - self.shown) * self.total
