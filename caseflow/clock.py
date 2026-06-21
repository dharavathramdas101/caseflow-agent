"""SimulatedClock: integer-day counter for fast-forwarding time in demos/tests."""


class SimulatedClock:
    def __init__(self, start_day: int = 0):
        self._day = start_day

    @property
    def day(self) -> int:
        return self._day

    def advance(self, days: int = 1) -> int:
        """Move clock forward N days; return new day."""
        self._day += days
        return self._day

    def set(self, day: int) -> None:
        """Jump to an absolute day (used by tests to set up scenario state)."""
        self._day = day

    def days_since(self, from_day: int) -> int:
        return self._day - from_day

    def to_dict(self) -> dict:
        return {"day": self._day}

    @classmethod
    def from_dict(cls, d: dict) -> "SimulatedClock":
        return cls(start_day=d["day"])

    def __repr__(self) -> str:
        return f"SimulatedClock(day={self._day})"
