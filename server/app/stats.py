"""Daily time totals ("where did my time go?"), as pure functions.

Like app/timer.py, nothing here touches the database, FastAPI or the real
clock. The current time (`now`) and the user's time zone (`tz`) are passed in.

Times are stored in UTC, but a "day" means the user's own calendar day, so
every interval is cut at the user's local midnights before it is added up.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from typing import Protocol

from app.timer import TimeSpan, ms_between


class SessionLike(Protocol):
    """The parts of a FocusSession these functions read."""

    started_at: datetime
    ended_at: datetime | None
    paused_ms: int
    paused_at: datetime | None
    breaks: Sequence[TimeSpan]


class TaskLike(Protocol):
    estimate_min: int
    completed_at: datetime | None


@dataclass
class DayTotals:
    day: date
    estimated_min: int = 0
    focused_ms: int = 0
    break_ms: int = 0
    tasks_finished: int = 0


def local_midnight(day: date, tz: tzinfo) -> datetime:
    """The moment `day` starts in time zone `tz`, as a UTC datetime.

    Converting to UTC matters: Python subtracts two datetimes that share a
    tzinfo by wall-clock time, which is an hour off across a DST change.
    """
    return datetime.combine(day, time(), tzinfo=tz).astimezone(UTC)


def local_date(moment: datetime, tz: tzinfo) -> date:
    return moment.astimezone(tz).date()


def day_range(today: date, days: int) -> list[date]:
    """The last `days` dates, oldest first, ending with `today`."""
    return [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


def split_by_day(start: datetime, end: datetime, tz: tzinfo) -> dict[date, int]:
    """Milliseconds of the interval start→end that fall on each local day.

    An interval from 23:00 to 01:00 gives one hour to each of the two days.
    A day that has 23 or 25 hours because of DST is handled correctly,
    because each day's end is a real moment (the next local midnight).
    """
    result: dict[date, int] = defaultdict(int)
    # Do all the math in UTC, where every hour is a real hour.
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    if end <= start:
        return result

    day = local_date(start, tz)
    cursor = start
    while cursor < end:
        next_midnight = local_midnight(day + timedelta(days=1), tz)
        chunk_end = min(end, next_midnight)
        if chunk_end > cursor:
            result[day] += ms_between(cursor, chunk_end)
        cursor = chunk_end
        day += timedelta(days=1)
    return result


def spans_by_day(spans: Iterable[TimeSpan], end: datetime, tz: tzinfo) -> dict[date, int]:
    """Total time per day for spans (like breaks). An open span runs until `end`."""
    result: dict[date, int] = defaultdict(int)
    for span in spans:
        span_end = min(span.ended_at or end, end)
        for day, ms in split_by_day(span.started_at, span_end, tz).items():
            result[day] += ms
    return result


def spread(total: int, weights: dict[date, int]) -> dict[date, int]:
    """Share `total` across days in proportion to `weights`, in whole numbers.

    The shares always add up to exactly `total` (any rounding left over goes
    to the last day).
    """
    weight_sum = sum(weights.values())
    if total <= 0 or weight_sum <= 0:
        return {}
    days = sorted(day for day, weight in weights.items() if weight > 0)
    shares = {day: total * weights[day] // weight_sum for day in days}
    shares[days[-1]] += total - sum(shares.values())
    return shares


def session_by_day(
    session: SessionLike, now: datetime, tz: tzinfo
) -> tuple[dict[date, int], dict[date, int]]:
    """How much focus time and break time a session had on each local day.

    Focus time = wall-clock time − breaks − pauses, per day.

    Breaks and the pause that is happening right now are exact intervals.
    Earlier pauses are only stored as one total (`paused_ms`), without dates,
    so that total is spread over the session's days in proportion to how much
    unpaused time each day had. That is exact for any session that stays
    within one day, which is nearly all of them.
    """
    end = session.ended_at or now
    wall = split_by_day(session.started_at, end, tz)
    breaks = spans_by_day(session.breaks, end, tz)
    open_pause = split_by_day(session.paused_at, end, tz) if session.paused_at else {}

    active = {
        day: max(0, ms - breaks.get(day, 0) - open_pause.get(day, 0))
        for day, ms in wall.items()
    }
    past_pauses = spread(min(session.paused_ms, sum(active.values())), active)
    focus = {day: max(0, ms - past_pauses.get(day, 0)) for day, ms in active.items()}
    return focus, dict(breaks)


def daily_totals(
    sessions: Iterable[SessionLike],
    finished_tasks: Iterable[TaskLike],
    days: Sequence[date],
    now: datetime,
    tz: tzinfo,
) -> list[DayTotals]:
    """One DayTotals per day in `days` (in the same order), zero-filled.

    Planned time for a day is the estimate of every task finished that day,
    so "planned vs. focused" compares like with like.
    """
    totals = {day: DayTotals(day) for day in days}

    for session in sessions:
        focus, breaks = session_by_day(session, now, tz)
        for day, ms in focus.items():
            if day in totals:
                totals[day].focused_ms += ms
        for day, ms in breaks.items():
            if day in totals:
                totals[day].break_ms += ms

    for task in finished_tasks:
        if task.completed_at is None:
            continue
        day = local_date(task.completed_at, tz)
        if day in totals:
            totals[day].tasks_finished += 1
            totals[day].estimated_min += task.estimate_min

    return [totals[day] for day in days]
