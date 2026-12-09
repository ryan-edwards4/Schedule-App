"""Timer and break-budget rules, as pure functions.

Nothing here touches the database, FastAPI, or the real clock: every function
gets the current time passed in as `now`. That makes the rules easy to test
with exact, made-up times, and keeps them in one place.

Time is always calculated from timestamps, never counted down, so the answer
is right no matter when you ask (after a page reload, a server restart, or a
laptop waking up from sleep).
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol

MINUTES_PER_BREAK = 30  # one break is earned per 30 minutes of estimate
BREAK_MINUTES = 5
BREAK_MS = BREAK_MINUTES * 60_000

SessionState = Literal["running", "paused", "on_break", "finished"]


class TimeSpan(Protocol):
    """Anything with a start and an optional end, like a Break row."""

    started_at: datetime
    ended_at: datetime | None


def utcnow() -> datetime:
    """The real clock. Routes call this; tests replace it with a fake clock."""
    return datetime.now(UTC)


def ms_between(start: datetime, end: datetime) -> int:
    """Whole milliseconds from start to end."""
    return (end - start) // timedelta(milliseconds=1)


def break_budget(estimate_min: int) -> int:
    """How many breaks a task earns: 2 per hour of estimate, rounded down."""
    return estimate_min // MINUTES_PER_BREAK


def breaks_left(estimate_min: int, breaks_used: int) -> int:
    return max(0, break_budget(estimate_min) - breaks_used)


def open_span[T: TimeSpan](spans: Sequence[T]) -> T | None:
    """The span that has started but not ended yet, if any."""
    return next((s for s in spans if s.ended_at is None), None)


def session_state(
    ended_at: datetime | None,
    paused_at: datetime | None,
    breaks: Sequence[TimeSpan],
) -> SessionState:
    if ended_at is not None:
        return "finished"
    if open_span(breaks) is not None:
        return "on_break"
    if paused_at is not None:
        return "paused"
    return "running"


def focus_elapsed_ms(
    started_at: datetime,
    ended_at: datetime | None,
    paused_ms: int,
    paused_at: datetime | None,
    breaks: Sequence[TimeSpan],
    now: datetime,
) -> int:
    """Time actually spent focusing: wall-clock time minus pauses and breaks."""
    end = ended_at or now
    total = ms_between(started_at, end)
    paused = paused_ms + (ms_between(paused_at, end) if paused_at else 0)
    on_break = sum(ms_between(b.started_at, b.ended_at or end) for b in breaks)
    return max(0, total - paused - on_break)


def remaining_ms(estimate_min: int, focus_ms: int) -> int:
    """Focus time left. Negative means you've gone over the estimate."""
    return estimate_min * 60_000 - focus_ms


def break_remaining_ms(break_started_at: datetime, now: datetime) -> int:
    """Time left in a running break. Negative means the break ran over."""
    return BREAK_MS - ms_between(break_started_at, now)
